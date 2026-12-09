from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv
from celery.result import AsyncResult
from tasks import celery
from tasks.processing_task import process_receipt_task
from utils.logger import log_processing, log_error
from config import config
import uuid
import os
import json
import glob
import time

# 加载 .env 文件（如果存在，Docker 环境中通常不存在）
env_file = os.path.join(os.path.dirname(__file__), '.env')
if os.path.exists(env_file):
    load_dotenv(env_file)
    print('[INFO] .env 文件加载完成')
else:
    print('[INFO] .env 文件不存在，使用环境变量或默认值')

app = Flask(__name__)
app.config.from_object(config['default'])

# ============================================================
# 生产环境安全检查
# ============================================================
def _security_check():
    """启动时检查关键安全配置"""
    flask_env = os.environ.get('FLASK_ENV', 'development')
    is_production = flask_env.lower() == 'production'

    print(f'[INFO] FLASK_ENV={flask_env}')
    print(f'[INFO] SECRET_KEY={"已配置" if os.environ.get("SECRET_KEY") else "未配置"}')
    print(f'[INFO] API_KEY={"已配置" if os.environ.get("API_KEY") else "未配置"}')

    # 检查 SECRET_KEY
    secret_key = app.config.get('SECRET_KEY', '')
    if not secret_key or secret_key == 'dev-secret-key-change-in-production':
        if is_production:
            raise RuntimeError(
                '生产环境必须设置 SECRET_KEY 环境变量！\n'
                '请在 .env 文件或系统环境中设置：SECRET_KEY=<随机字符串>'
            )
        else:
            print('[WARNING] SECRET_KEY 未配置，已使用随机值。生产环境务必配置！')

    # 检查 API_KEY（如果使用 API 上传功能）
    api_key = app.config.get('API_KEY', '') or os.environ.get('API_KEY', '')
    if not api_key:
        if is_production:
            print('[WARNING] API_KEY 未配置，/api/upload 端点将不可用')
        # 开发环境允许不配置 API_KEY

_security_check()

# ============================================================
# CSRF 保护
# ============================================================
csrf = CSRFProtect(app)

# ============================================================
# 速率限制器
# ============================================================
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://",
    strategy="fixed-window",
)

RETURN_FILE_PATH = os.path.join(os.path.dirname(__file__), '退货数据.xlsx')

# 文件清理器只在 Celery Worker 进程启动（避免多进程重复执行）
# Flask 进程不启动清理器，防止 debug reloader 重启时杀掉清理线程

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/app')
def app_page():
    return render_template('app.html')

@app.route('/upload', methods=['POST'])
@limiter.limit("10 per minute", error_message="上传过于频繁，请稍后再试")
def upload():
    try:
        if 'file' not in request.files:
            return jsonify({'error': '没有上传文件'}), 400
        
        file = request.files['file']
        hotel_name = request.form.get('hotel_name', '').strip()
        output_mode = request.form.get('output_mode', 'single')
        generate_letter = request.form.get('generate_letter', 'false') == 'true'
        hotel_address = request.form.get('hotel_address', '').strip()
        finance_contact = request.form.get('finance_contact', '').strip()
        email_address = request.form.get('email_address', '').strip()
        employee_department = request.form.get('employee_department', '').strip()
        employee_department_name = employee_department if employee_department else '员工餐厅'
        
        if not hotel_name:
            return jsonify({'error': '请输入酒店名称'}), 400
        
        if file.filename == '':
            return jsonify({'error': '没有选择文件'}), 400
        
        session_id = str(uuid.uuid4())
        
        filename = f"{session_id}_{file.filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        if not file_path.endswith(('.xlsx', '.xls')):
            return jsonify({'error': '不支持的文件格式，请上传.xlsx或.xls文件'}), 400
        
        file_size = os.path.getsize(file_path)
        if file_size > 50 * 1024 * 1024:
            return jsonify({'error': f'文件过大，最大支持50MB'}), 400
        
        log_processing(session_id, hotel_name, file.filename, 'uploaded', '文件上传成功')
        
        task = process_receipt_task.delay(session_id, file_path, hotel_name, output_mode, generate_letter, hotel_address, finance_contact, email_address, RETURN_FILE_PATH, employee_department_name)
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'task_id': task.id
        })

    except Exception as e:
        log_error(session_id if 'session_id' in dir() else 'unknown', type(e).__name__, str(e))
        return jsonify({'error': str(e)}), 500


# ============================================================
# API 上传端点（带认证 + 同步等待）
# ============================================================
API_UPLOAD_TIMEOUT = 300  # 最长等待 5 分钟
API_UPLOAD_POLL_INTERVAL = 2  # 每 2 秒轮询一次


def _check_api_key():
    """验证 API Key，失败返回 (None, error_response)"""
    api_key = app.config.get('API_KEY', '') or os.environ.get('API_KEY', '')
    if not api_key:
        return None, (jsonify({'error': 'API 未配置，请联系管理员'}), 503)

    provided_key = request.headers.get('X-API-Key', '')
    if not provided_key or provided_key != api_key:
        return None, (jsonify({'error': 'API Key 无效或缺失'}), 401)
    return api_key, None


@app.route('/api/upload', methods=['POST'])
@limiter.limit("5 per minute", error_message="API 调用过于频繁，请稍后再试")
@csrf.exempt
def api_upload():
    """
    API 上传接口：认证 → 上传 → 同步等待处理 → 返回下载链接。

    请求头: X-API-Key: <your-api-key>
    表单字段:
      - file: Excel 文件（必填）
      - hotel_name: 酒店名称（必填）
      - output_mode: 输出模式，single / by_tax_all（默认 single）
      - generate_letter: 是否生成确认函，true / false（默认 false）
      - hotel_address: 酒店地址（可选）
      - finance_contact: 财务联系人（可选）
      - email_address: 邮箱地址（可选）
      - employee_department: 员工部门（可选）

    返回:
      成功: {
        "success": true,
        "session_id": "...",
        "summary": { ... },
        "download": {
          "zip": "/download/zip/<session_id>",
          "letter_zip": "/download/zip/<session_id>/letter"  // 仅当 generate_letter=true
        }
      }
      超时: {
        "success": false,
        "error": "processing_timeout",
        "message": "处理超时，请稍后通过 /status/<task_id> 查询进度",
        "task_id": "..."
      }
      失败: {
        "success": false,
        "error": "processing_failed",
        "message": "...",
        "error_detail": { ... }
      }
    """
    # 1. 认证
    _, err = _check_api_key()
    if err:
        return err

    try:
        # 2. 参数校验（复用 /upload 的逻辑）
        if 'file' not in request.files:
            return jsonify({'error': '没有上传文件'}), 400

        file = request.files['file']
        hotel_name = request.form.get('hotel_name', '').strip()
        output_mode = request.form.get('output_mode', 'single')
        generate_letter = request.form.get('generate_letter', 'false') == 'true'
        hotel_address = request.form.get('hotel_address', '').strip()
        finance_contact = request.form.get('finance_contact', '').strip()
        email_address = request.form.get('email_address', '').strip()
        employee_department = request.form.get('employee_department', '').strip()
        employee_department_name = employee_department if employee_department else '员工餐厅'

        if not hotel_name:
            return jsonify({'error': '请输入酒店名称'}), 400
        if file.filename == '':
            return jsonify({'error': '没有选择文件'}), 400

        session_id = str(uuid.uuid4())
        filename = f"{session_id}_{file.filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

        if not file_path.endswith(('.xlsx', '.xls')):
            return jsonify({'error': '不支持的文件格式'}), 400

        file_size = os.path.getsize(file_path)
        if file_size > 50 * 1024 * 1024:
            return jsonify({'error': '文件过大，最大支持50MB'}), 400

        log_processing(session_id, hotel_name, file.filename, 'uploaded', 'API 文件上传成功')

        # 3. 提交 Celery 任务
        task = process_receipt_task.delay(
            session_id, file_path, hotel_name, output_mode,
            generate_letter, hotel_address, finance_contact,
            email_address, RETURN_FILE_PATH, employee_department_name
        )

        # 4. 同步等待处理完成
        deadline = time.time() + API_UPLOAD_TIMEOUT
        while time.time() < deadline:
            task_result = task.get(timeout=API_UPLOAD_POLL_INTERVAL)

            # 检查是否是验证错误（非异常，而是返回了 error 标记）
            if isinstance(task_result, dict) and task_result.get('error'):
                error_detail = task_result.get('error_detail', {
                    'type': task_result.get('error_type', 'ValidationError'),
                    'message': task_result.get('error_message', '处理失败'),
                })
                return jsonify({
                    'success': False,
                    'error': 'processing_failed',
                    'message': error_detail.get('message', '处理失败'),
                    'error_detail': error_detail,
                }), 400

            # 正常完成
            if isinstance(task_result, dict) and 'files' in task_result:
                summary = task_result.get('summary', {})
                download_urls = {
                    'zip': f'/download/zip/{session_id}',
                }
                if task_result.get('letter_zip_file'):
                    download_urls['letter_zip'] = f'/download/zip/{session_id}/letter'

                return jsonify({
                    'success': True,
                    'session_id': session_id,
                    'summary': {
                        'hotel_name': summary.get('hotel_name', hotel_name),
                        'supplier_count': summary.get('supplier_count', 0),
                        'total_records': summary.get('total_records', 0),
                        'return_records': summary.get('return_records', 0),
                        'file_count': len(task_result.get('files', [])),
                    },
                    'download': download_urls,
                })

        # 5. 超时
        return jsonify({
            'success': False,
            'error': 'processing_timeout',
            'message': f'处理超时（>{API_UPLOAD_TIMEOUT}秒），请稍后通过 /status/{task.id} 查询进度',
            'task_id': task.id,
            'session_id': session_id,
        }), 202  # 202 Accepted — 处理仍在进行中

    except Exception as e:
        log_error(session_id if 'session_id' in dir() else 'unknown', type(e).__name__, str(e))
        return jsonify({
            'success': False,
            'error': 'processing_failed',
            'message': str(e),
        }), 500

@app.route('/status/<task_id>')
def task_status(task_id):
    try:
        from tasks import celery
        task = AsyncResult(task_id, app=celery)

        if task.state == 'PENDING':
            response = {
                'state': 'PENDING',
                'status': '任务等待中...',
                'step': 0,
                'step_name': '',
                'steps': [
                    {'id': s['id'], 'name': s['name'], 'description': s['description'], 'status': 'pending'}
                    for s in __import__('tasks.processing_task', fromlist=['PROCESSING_STEPS']).PROCESSING_STEPS
                ],
                'log_entries': [],
            }
        elif task.state == 'PROGRESS':
            info = task.info if task.info else {}
            response = {
                'state': 'PROGRESS',
                'current': info.get('current', 0),
                'total': info.get('total', 100),
                'status': info.get('status', ''),
                'step': info.get('step', 0),
                'step_name': info.get('step_name', ''),
                'steps': info.get('steps', []),
                'log_entries': info.get('log_entries', []),
            }
        elif task.state == 'SUCCESS':
            result = task.result if task.result else {}
            # 检查结果中是否包含错误（验证失败的情况）
            if isinstance(result, dict) and result.get('error'):
                response = {
                    'state': 'FAILURE',
                    'error': result.get('error_detail', {
                        'type': result.get('error_type', 'ValidationError'),
                        'message': result.get('error_message', '处理失败'),
                        'title': '文件格式不正确',
                        'suggestion': '请确保您的 Excel 表格包含所有必要的列后重新上传。',
                    }),
                    'missing': result.get('missing', []),
                }
            else:
                response = {'state': 'SUCCESS', 'result': result}
        elif task.state == 'FAILURE':
            info = task.info if task.info else {}
            if isinstance(info, dict):
                response = {
                    'state': 'FAILURE',
                    'step': info.get('step', 0),
                    'steps': info.get('steps', []),
                    'log_entries': info.get('log_entries', []),
                    'error': info.get('error', {
                        'type': 'UnknownError',
                        'message': '处理失败',
                        'title': '处理过程中发生错误',
                        'suggestion': '请检查文件后重试，或联系管理员。',
                    }),
                }
            else:
                response = {
                    'state': 'FAILURE',
                    'error': {
                        'type': 'UnknownError',
                        'message': str(info) if info else '处理失败',
                        'title': '处理过程中发生错误',
                        'suggestion': '请检查文件后重试，或联系管理员。',
                    },
                }
        else:
            response = {
                'state': task.state,
                'status': str(task.info) if task.info else '',
                'step': 0,
                'step_name': '',
                'steps': [],
                'log_entries': [],
            }

        return jsonify(response)
    except Exception as e:
        return jsonify({'state': 'ERROR', 'error': str(e)}), 500


@app.route('/api/error/<session_id>')
def api_error(session_id):
    """返回指定会话的错误详情，供 error_report.html 使用"""
    try:
        # 从 Celery 结果后端查找该 session 相关的失败任务
        # 通过扫描 logs/error.log 获取最近的错误记录
        error_log_path = os.path.join(os.path.dirname(__file__), 'logs', 'error.log')
        error_info = {
            'session_id': session_id,
            'error_type': '未知错误',
            'error_message': '未找到该会话的错误记录',
            'traceback': None,
        }

        if os.path.exists(error_log_path):
            with open(error_log_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            # 从后往前查找包含该 session_id 的错误记录
            for line in reversed(lines):
                if session_id in line:
                    try:
                        data = json.loads(line.strip().split(' - ', 3)[-1] if ' - ' in line else line)
                        if isinstance(data, dict):
                            error_info['error_type'] = data.get('error_type', '未知错误')
                            error_info['error_message'] = data.get('error_message', '未知错误')
                            error_info['traceback'] = data.get('traceback')
                            break
                    except (json.JSONDecodeError, IndexError):
                        continue

        return jsonify(error_info)
    except Exception as e:
        return jsonify({
            'session_id': session_id,
            'error_type': 'APIError',
            'error_message': str(e),
            'traceback': None,
        }), 500

@app.route('/result/<session_id>')
def result(session_id):
    return render_template('result.html', session_id=session_id)


@app.route('/api/result/<session_id>')
def api_result(session_id):
    """返回指定 session 的处理结果（JSON），供 result.html 异步渲染"""
    from tasks import celery
    from utils.logger import log_cleanup
    import json

    log_cleanup(session_id, 'api_result', 'started')

    # 优先从 session 缓存（如果存在）拿
    # 退而求其次：扫 outputs 目录推断
    result_data = {
        'session_id': session_id,
        'has_files': False,
        'summary': {},
        'downloads': {},
        'files': [],
    }

    # 1. 检查 outputs 目录
    output_dir = os.path.join(app.config['OUTPUT_FOLDER'], session_id)
    if os.path.exists(output_dir):
        # 收集所有 .xlsx 文件
        xlsx_files = [f for f in os.listdir(output_dir) if f.endswith('.xlsx')]
        zip_file = os.path.join(output_dir, f'{session_id}.zip')
        letter_zip = os.path.join(output_dir, f'{session_id}_letter.zip')

        result_data['has_files'] = bool(xlsx_files or os.path.exists(zip_file))
        result_data['files'] = [{
            'name': f,
            'url': f'/download/{session_id}/{f}',
            'size': os.path.getsize(os.path.join(output_dir, f)),
        } for f in sorted(xlsx_files)]

        if os.path.exists(zip_file):
            result_data['downloads']['zip'] = f'/download/zip/{session_id}'
        if os.path.exists(letter_zip):
            result_data['downloads']['letter_zip'] = f'/download/zip/{session_id}/letter'

        # 摘要（从文件名推断 hotel_name）
        if xlsx_files:
            # 取第一个文件名作为 hotel_name 提示
            result_data['summary']['hotel_name'] = xlsx_files[0].split('-')[-1].replace('.xlsx', '') if '-' in xlsx_files[0] else ''
            result_data['summary']['file_count'] = len(xlsx_files)
            result_data['summary']['has_zip'] = os.path.exists(zip_file)
            result_data['summary']['has_letter'] = os.path.exists(letter_zip)

    log_cleanup(session_id, 'api_result', 'success', {
        'has_files': result_data['has_files'],
        'file_count': len(result_data['files']),
    })

    return jsonify(result_data)

@app.route('/download/<session_id>/<filename>')
def download_file(session_id, filename):
    file_path = os.path.join(app.config['OUTPUT_FOLDER'], session_id, filename)
    if not os.path.exists(file_path):
        return jsonify({'error': '文件不存在'}), 404
    
    return send_file(file_path, as_attachment=True)

@app.route('/download/zip/<session_id>')
def download_zip(session_id):
    zip_path = os.path.join(app.config['OUTPUT_FOLDER'], session_id, f'{session_id}.zip')
    if not os.path.exists(zip_path):
        return jsonify({'error': '压缩包不存在'}), 404
    
    return send_file(zip_path, as_attachment=True, download_name='供应商明细.zip')

@app.route('/download/zip/<session_id>/letter')
def download_letter_zip(session_id):
    zip_path = os.path.join(app.config['OUTPUT_FOLDER'], session_id, f'{session_id}_letter.zip')
    if not os.path.exists(zip_path):
        return jsonify({'error': '确认函压缩包不存在'}), 404
    
    return send_file(zip_path, as_attachment=True, download_name='供应商对账确认函.zip')

@app.route('/cleanup/<session_id>', methods=['POST'])
@csrf.exempt
def cleanup_session(session_id):
    """清理指定 session 的所有文件（outputs 目录 + uploads 中匹配的文件）"""
    import shutil
    import glob
    from utils.logger import log_cleanup

    log_cleanup(session_id, 'frontend_countdown', 'started', {
        'remote_addr': request.remote_addr,
    })

    cleaned = []

    # 1. 清理 outputs 下的 session 目录
    session_output_path = os.path.join(app.config['OUTPUT_FOLDER'], session_id)
    if os.path.exists(session_output_path):
        try:
            file_count = sum(len(files) for _, _, files in os.walk(session_output_path))
            shutil.rmtree(session_output_path)
            cleaned.append(f'outputs/{session_id}')
            log_cleanup(session_id, 'frontend_countdown', 'partial',
                        {'phase': 'outputs_deleted', 'files_deleted': file_count})
        except OSError as e:
            log_cleanup(session_id, 'frontend_countdown', 'failed',
                        {'phase': 'outputs', 'error': str(e)})
            return jsonify({'success': False, 'message': f'清理 outputs 失败: {e}'}), 500

    # 2. 清理 uploads 中以 session_id 开头的文件
    upload_pattern = os.path.join(app.config['UPLOAD_FOLDER'], f'{session_id}_*')
    for upload_file in glob.glob(upload_pattern):
        try:
            if os.path.isdir(upload_file):
                shutil.rmtree(upload_file)
            else:
                os.remove(upload_file)
            cleaned.append(os.path.basename(upload_file))
        except OSError as e:
            log_cleanup(session_id, 'frontend_countdown', 'failed',
                        {'phase': 'uploads', 'file': upload_file, 'error': str(e)})
            return jsonify({'success': False, 'message': f'清理 uploads 失败: {e}'}), 500

    if cleaned:
        log_cleanup(session_id, 'frontend_countdown', 'success',
                    {'total_cleaned': len(cleaned), 'items': cleaned})
        return jsonify({
            'success': True,
            'message': f'已清理 {len(cleaned)} 项',
            'cleaned': cleaned,
        })

    log_cleanup(session_id, 'frontend_countdown', 'skipped',
                {'reason': 'no_files_found'})
    return jsonify({'success': False, 'message': '文件不存在或已被清理'})

@app.route('/error/<session_id>')
def error_report(session_id):
    return render_template('error_report.html', session_id=session_id)

@app.route('/sw.js')
def service_worker():
    """Serve Service Worker from root path (required for SW scope)"""
    return send_from_directory('static', 'sw.js', mimetype='application/javascript')


@app.route('/offline')
def offline():
    """PWA 离线页面"""
    return render_template('offline.html')

if __name__ == '__main__':
    port = int(os.environ.get('APP_PORT', 15002))
    app.run(debug=True, host='0.0.0.0', port=port)
