from celery import current_task
from tasks import celery
from utils.excel_parser import ExcelParser
from utils.data_processor import DataProcessor
from utils.excel_generator import ExcelGenerator
from utils.logger import log_processing, log_error
from config import config
import os
import traceback
import pandas as pd
from datetime import datetime

OUTPUT_FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'outputs')

# ============================================================
# 处理步骤定义
# ============================================================
PROCESSING_STEPS = [
    {'id': 1, 'name': '文件验证', 'description': '检查文件格式和必要列'},
    {'id': 2, 'name': '解析数据', 'description': '读取 Excel 并检测标题行'},
    {'id': 3, 'name': '数据分组与预处理', 'description': '按供应商分组、品类分类、退货处理'},
    {'id': 4, 'name': '生成供应商文件', 'description': '为每个供应商生成对账单'},
    {'id': 5, 'name': '创建压缩包', 'description': '打包所有文件'},
    {'id': 6, 'name': '清理与完成', 'description': '清理临时文件'},
]

# ============================================================
# 错误分类与建议
# ============================================================
ERROR_SUGGESTIONS = {
    'FileValidationError': {
        'title': '文件格式不正确',
        'suggestion': '请确保您的 Excel 表格包含所有必要的列（收货日期、收货单号、商品名称等），然后重新上传。'
    },
    'FileNotFoundError': {
        'title': '文件未找到',
        'suggestion': '上传的文件可能已被清理或路径错误，请重新上传文件。'
    },
    'PermissionError': {
        'title': '权限不足',
        'suggestion': '系统无法访问所需文件，请联系管理员检查文件权限。'
    },
    'ValueError': {
        'title': '数据格式错误',
        'suggestion': 'Excel 文件中的数据格式可能不正确，请检查日期、数字等字段格式。'
    },
    'KeyError': {
        'title': '缺少必要数据',
        'suggestion': 'Excel 文件中缺少必要的列或数据，请检查文件内容后重新上传。'
    },
}

# 必填列定义
REQUIRED_COLUMNS = [
    '收货日期', '收货单号', '商品名称', '实收数量', '基本单位',
    '单价(结算)', '小计金额(结算)', '税额(结算)', '小计价税(结算)',
    '税率', '供应商/备用金报销账户', '商品分类'
]


def validate_file_columns(file_path):
    """
    快速验证文件是否包含必要的列。
    使用 ExcelParser.detect_header_row 一次性内存扫描，
    不再做重复 IO 读取。
    返回 (is_valid, missing_columns, found_columns)
    """
    try:
        key_columns = ['收货日期', '供应商/备用金报销账户', '商品分类']
        header_row, found_header = ExcelParser.detect_header_row(file_path, key_columns)

        if not found_header:
            return False, ['文件格式不正确：未找到必要的标题行（收货日期、供应商/备用金报销账户、商品分类）'], []

        df = pd.read_excel(file_path, header=header_row, nrows=1)
        found_columns = list(df.columns)
        missing = [col for col in REQUIRED_COLUMNS if col not in found_columns]
        return len(missing) == 0, missing, found_columns
    except Exception as e:
        return False, [f'文件读取失败：{str(e)}'], []


class FileValidationError(Exception):
    """文件格式验证错误，提供友好的错误信息"""
    def __init__(self, missing_columns, found_columns=None):
        self.missing_columns = missing_columns
        self.found_columns = found_columns or []
        message = (
            f"文件格式不正确，缺少必要的列：\n"
            f"{', '.join(missing_columns)}\n\n"
            f"请确保您的 Excel 表格包含以上所有列，"
            f"然后重新上传。"
        )
        super().__init__(message)


def _get_tax_label(tax_rate):
    """获取税率标签"""
    if pd.notna(tax_rate) and tax_rate != 0:
        return str(int(tax_rate * 100)) + 'Pct'
    return '0Pct'


@celery.task(bind=True)
def process_receipt_task(self, session_id, file_path, hotel_name, output_mode,
                         generate_letter=False, hotel_address='', finance_contact='',
                         email_address='', return_file_path=None,
                         employee_department_name='员工餐厅'):
    # ================================================================
    # 初始化步骤跟踪和日志收集
    # ================================================================
    log_entries = []
    current_step = 0

    def _log(level, message):
        """记录一条日志到内存列表，同时写入文件日志"""
        entry = {
            'time': datetime.now().strftime('%H:%M:%S'),
            'level': level,
            'message': message
        }
        log_entries.append(entry)
        if level == 'error':
            log_error(session_id, level, message)
        else:
            log_processing(session_id, hotel_name, os.path.basename(file_path), level, message)

    def _report_step(step_id, current, total, status):
        """统一的状态报告：包含步骤、日志、进度"""
        nonlocal current_step
        current_step = step_id
        steps_info = []
        for s in PROCESSING_STEPS:
            if s['id'] < step_id:
                steps_info.append({**s, 'status': 'done'})
            elif s['id'] == step_id:
                steps_info.append({**s, 'status': 'active'})
            else:
                steps_info.append({**s, 'status': 'pending'})

        current_task.update_state(
            state='PROGRESS',
            meta={
                'current': current,
                'total': total,
                'status': status,
                'step': step_id,
                'step_name': next((s['name'] for s in PROCESSING_STEPS if s['id'] == step_id), ''),
                'steps': steps_info,
                'log_entries': log_entries[-20:],  # 最近 20 条
            }
        )

    def _error_detail(error_type, error_message):
        """根据错误类型生成友好的错误详情"""
        suggestion_info = ERROR_SUGGESTIONS.get(error_type, {
            'title': '处理过程中发生错误',
            'suggestion': '请检查文件后重试，或联系管理员。'
        })
        return {
            'type': error_type,
            'message': error_message,
            'title': suggestion_info['title'],
            'suggestion': suggestion_info['suggestion'],
        }

    try:
        _log('info', '开始处理')

        # ─ 步骤 1：文件验证 ──
        _report_step(1, 0, 100, '正在验证文件格式...')

        is_valid, missing, found = validate_file_columns(file_path)
        if not is_valid:
            error_msg = f"缺少必要的列: {', '.join(missing)}"
            _log('error', error_msg)
            return {
                'error': True,
                'error_type': 'FileValidationError',
                'error_message': error_msg,
                'missing': missing,
                'error_detail': _error_detail('FileValidationError', error_msg),
            }

        _log('info', '文件格式验证通过')

        # ── 步骤 2：解析数据 ──
        _report_step(2, 5, 100, '正在解析文件...')

        header_row, _ = ExcelParser.detect_header_row(file_path)
        parser = ExcelParser(file_path, data_start_row=header_row,
                             return_file_path=return_file_path)
        df = parser.parse_receipt_only()
        date_range = parser.get_date_range(combined_df=df)
        suppliers = parser.get_suppliers(combined_df=df)

        _log('info', f'解析完成，共 {len(df)} 条记录，{len(suppliers)} 个供应商')

        # ── 步骤 3：数据分组与预处理 ──
        _report_step(3, 20, 100, '正在处理数据...')

        processor = DataProcessor(df, hotel_name)
        grouped_data = processor.group_by_supplier()
        supplier_list = list(grouped_data.items())
        total_suppliers = len(supplier_list)

        _log('info', f'数据分组完成，共 {total_suppliers} 个供应商')

        _report_step(3, 30, 100, '正在预处理供应商数据...')

        supplier_data_cache = {}

        for supplier_name, supplier_df in supplier_list:
            prepared_df = processor.prepare_supplier_df(supplier_df)
            summary = processor.calculate_summary(prepared_df)
            category_summary = processor.calculate_category_summary(
                prepared_df, employee_department_name
            )
            supplier_data_cache[supplier_name] = {
                'df': prepared_df,
                'summary': summary,
                'category_summary': category_summary,
            }

        return_count = 0
        return_suppliers = []
        if '退货标记' in df.columns:
            return_mask = df['退货标记'] == True
            return_count = int(return_mask.sum())
            if return_count > 0 and '供应商/备用金报销账户' in df.columns:
                return_suppliers = sorted(df.loc[return_mask, '供应商/备用金报销账户'].dropna().unique().tolist())
            _log('info', f'检测到 {return_count} 条退货记录')

        results = {
            'files': [],
            'zip_file': None,
            'summary': {
                'hotel_name': hotel_name,
                'date_range': date_range,
                'supplier_count': len(suppliers),
                'total_records': len(df),
                'return_records': return_count,
                'return_suppliers': return_suppliers,
                'generate_letter': generate_letter
            }
        }

        # ── 步骤 4：生成供应商文件 ──
        _report_step(4, 40, 100, '正在生成 Excel 文件...')

        output_dir = os.path.join(OUTPUT_FOLDER, session_id)
        os.makedirs(output_dir, exist_ok=True)

        idx = 0
        for supplier_name, data in supplier_data_cache.items():
            prepared_df = data['df']
            base_summary = data['summary']
            supplier_date_range = processor.get_supplier_date_range(prepared_df)
            sg = ExcelGenerator(hotel_name, supplier_date_range)

            if output_mode == 'single':
                details = prepared_df.to_dict('records')
                file_path = sg.create_supplier_file(
                    supplier_name, base_summary, details, output_dir)
                results['files'].append({
                    'supplier_name': supplier_name,
                    'file_path': file_path,
                    'file_name': os.path.basename(file_path),
                    'file_size': os.path.getsize(file_path)
                })

            elif output_mode == 'by_tax_all':
                if '税率' in prepared_df.columns and len(prepared_df['税率'].dropna().unique()) > 1:
                    for tax_rate, tax_df in prepared_df.groupby('税率', dropna=False):
                        tax_summary = processor.calculate_summary(tax_df)
                        tax_details = tax_df.to_dict('records')
                        tax_label = _get_tax_label(tax_rate)

                        file_path = sg.create_supplier_file_by_tax(
                            supplier_name, tax_label, tax_summary, tax_details, output_dir)
                        results['files'].append({
                            'supplier_name': supplier_name,
                            'file_path': file_path,
                            'file_name': os.path.basename(file_path),
                            'file_size': os.path.getsize(file_path)
                        })
                    idx += 1
                    continue

                tax_label = _get_tax_label(prepared_df['税率'].iloc[0] if '税率' in prepared_df.columns else 0)
                details = prepared_df.to_dict('records')
                file_path = sg.create_supplier_file_by_tax(
                    supplier_name, tax_label, base_summary, details, output_dir)
                results['files'].append({
                    'supplier_name': supplier_name,
                    'file_path': file_path,
                    'file_name': os.path.basename(file_path),
                    'file_size': os.path.getsize(file_path)
                })

            idx += 1
            progress = 40 + int(idx / total_suppliers * 35)
            _report_step(4, progress, 100,
                         f'正在生成供应商文件 {idx}/{total_suppliers}...')

        _log('info', f'已生成 {len(results["files"])} 个供应商文件')

        # ── 步骤 5：创建压缩包 ──
        _report_step(5, 80, 100, '正在创建压缩包...')

        file_paths = [f['file_path'] for f in results['files']]
        generator = ExcelGenerator(hotel_name, date_range)
        zip_path = generator.create_zip_archive(file_paths, output_dir, session_id)
        results['zip_file'] = os.path.basename(zip_path)

        _log('info', '压缩包创建完成')

        # 确认函生成
        if generate_letter and output_mode in ['single', 'by_tax_all']:
            _log('info', '正在生成对账确认函...')
            letter_files = generator.create_confirmation_letters(
                supplier_data_cache, processor, output_dir,
                hotel_address, finance_contact, email_address,
                output_mode, employee_department_name
            )
            for letter_file in letter_files:
                results['files'].append({
                    'supplier_name': (os.path.basename(letter_file).split('-')[1]
                                      if '-' in os.path.basename(letter_file) else '确认函'),
                    'file_path': letter_file,
                    'file_name': os.path.basename(letter_file),
                    'file_size': os.path.getsize(letter_file)
                })
            letter_zip_path = generator.create_zip_archive(
                letter_files, output_dir, f'{session_id}_letter')
            results['letter_zip_file'] = os.path.basename(letter_zip_path)
            _log('info', f'已生成 {len(letter_files)} 份确认函')

        # ── 步骤 6：清理与完成 ──
        _report_step(6, 95, 100, '正在清理临时文件...')

        original_file_path = file_path
        if os.path.exists(original_file_path):
            os.remove(original_file_path)

        _log('info', f'处理完成，共生成 {len(results["files"])} 个文件')

        return results

    except Exception as e:
        error_message = str(e)
        error_traceback = traceback.format_exc()
        error_type = type(e).__name__

        _log('error', f'{error_type}: {error_message}')

        # 构建完整步骤状态（当前步骤标记为 error）
        steps_info = []
        for s in PROCESSING_STEPS:
            if s['id'] < current_step:
                steps_info.append({**s, 'status': 'done'})
            elif s['id'] == current_step:
                steps_info.append({**s, 'status': 'error'})
            else:
                steps_info.append({**s, 'status': 'pending'})

        current_task.update_state(
            state='FAILURE',
            meta={
                'current': 0,
                'total': 100,
                'status': '处理失败',
                'step': current_step,
                'steps': steps_info,
                'log_entries': log_entries[-20:],
                'error': _error_detail(error_type, error_message),
            }
        )
        raise
