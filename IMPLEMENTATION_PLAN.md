# Flask收货明细处理项目 - 实施计划

## 📋 项目概述
开发一个Flask Web应用，将收货明细Excel文件按供应商分组整理成标准格式。

**技术栈**: Flask + Celery + Redis + APScheduler + pandas + openpyxl

---

## 🗂️ 第一阶段：环境准备

### 1.1 安装依赖

```bash
pip install Flask Celery redis APScheduler python-dotenv
```

### 1.2 启动Redis服务

```bash
brew services start redis
# 验证Redis运行
redis-cli ping  # 应该返回 PONG
```

### 1.3 创建目录结构

```bash
mkdir -p utils tasks templates static/css static/js uploads outputs logs tests
```

---

## 📝 第二阶段：创建配置文件

### 2.1 requirements.txt
```
Flask==3.0.0
Celery==5.3.4
redis==5.0.1
APScheduler==3.10.4
pandas==2.3.3
openpyxl==3.1.5
python-dotenv==1.0.0
```

### 2.2 config.py
```python
import os
from datetime import timedelta

class Config:
    """基础配置"""
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    
    # 文件上传配置
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
    OUTPUT_FOLDER = os.path.join(os.path.dirname(__file__), 'outputs')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB
    ALLOWED_EXTENSIONS = {'xlsx', 'xls'}
    
    # 数据处理配置
    DATA_START_ROW = 51
    FILE_CLEANUP_HOURS = 1
    
    # 日志配置
    LOG_FOLDER = os.path.join(os.path.dirname(__file__), 'logs')
    LOG_LEVEL = 'INFO'
    
    # Celery配置
    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
    CELERY_TASK_TRACK_STARTED = True
    CELERY_TASK_TIME_LIMIT = 30 * 60
    
    # 定时任务配置
    SCHEDULER_API_ENABLED = True
    SCHEDULER_TIMEZONE = 'Asia/Shanghai'

class DevelopmentConfig(Config):
    DEBUG = True
    CELERY_BROKER_URL = 'redis://localhost:6379/0'
    CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'

class ProductionConfig(Config):
    DEBUG = False
    CELERY_BROKER_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
```

### 2.3 .env.example
```
FLASK_ENV=development
SECRET_KEY=your-secret-key-here
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

---

## 🔧 第三阶段：创建工具模块

### 3.1 utils/__init__.py
```python
from .logger import app_logger, task_logger, error_logger, log_processing, log_error
from .file_cleaner import FileCleaner

__all__ = [
    'app_logger', 'task_logger', 'error_logger',
    'log_processing', 'log_error',
    'FileCleaner'
]
```

### 3.2 utils/logger.py
```python
import os
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler

def setup_logger(name, log_file, level=logging.INFO):
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    handler = RotatingFileHandler(
        log_file, 
        maxBytes=10*1024*1024,
        backupCount=5,
        encoding='utf-8'
    )
    handler.setFormatter(formatter)
    
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.addHandler(handler)
    
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    return logger

app_logger = setup_logger('app', 'logs/app.log')
task_logger = setup_logger('task', 'logs/task.log')
error_logger = setup_logger('error', 'logs/error.log', level=logging.ERROR)

def log_processing(session_id, hotel_name, file_name, status, message):
    task_logger.info({
        'timestamp': datetime.now().isoformat(),
        'session_id': session_id,
        'hotel_name': hotel_name,
        'file_name': file_name,
        'status': status,
        'message': message
    })

def log_error(session_id, error_type, error_message, traceback=None):
    error_logger.error({
        'timestamp': datetime.now().isoformat(),
        'session_id': session_id,
        'error_type': error_type,
        'error_message': error_message,
        'traceback': traceback
    })
```

### 3.3 utils/excel_parser.py
```python
import pandas as pd
from datetime import datetime

class ExcelParser:
    def __init__(self, file_path, data_start_row=51):
        self.file_path = file_path
        self.data_start_row = data_start_row
    
    def parse_receipt(self):
        df = pd.read_excel(self.file_path, header=self.data_start_row)
        
        required_columns = [
            '收货日期', '订单号', '商品名称', '实收数量', '基本单位',
            '单价(结算)', '小计金额(结算)', '税额(结算)', '小计价税(结算)',
            '部门', '税率', '供应商/备用金报销账户', '商品分类'
        ]
        
        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            raise ValueError(f"缺少必要的列: {', '.join(missing)}")
        
        return df[required_columns]
    
    def get_date_range(self):
        df = pd.read_excel(self.file_path, header=self.data_start_row)
        if '收货日期' not in df.columns:
            raise ValueError("缺少收货日期列")
        
        min_date = df['收货日期'].min()
        max_date = df['收货日期'].max()
        
        if pd.isna(min_date) or pd.isna(max_date):
            raise ValueError("收货日期数据为空")
        
        min_date = pd.to_datetime(min_date).strftime('%Y-%m-%d')
        max_date = pd.to_datetime(max_date).strftime('%Y-%m-%d')
        
        return f"{min_date} 至 {max_date}"
    
    def get_suppliers(self):
        df = pd.read_excel(self.file_path, header=self.data_start_row)
        if '供应商/备用金报销账户' not in df.columns:
            raise ValueError("缺少供应商列")
        
        return df['供应商/备用金报销账户'].unique().tolist()
```

### 3.4 utils/data_processor.py
```python
import pandas as pd

class DataProcessor:
    def __init__(self, df, hotel_name):
        self.df = df
        self.hotel_name = hotel_name
    
    def group_by_supplier(self):
        grouped = self.df.groupby('供应商/备用金报销账户')
        return {name: group for name, group in grouped}
    
    def calculate_summary(self, supplier_df):
        return {
            '小计金额(结算)': round(supplier_df['小计金额(结算)'].sum(), 2),
            '税额(结算)': round(supplier_df['税额(结算)'].sum(), 2),
            '小计价税(结算)': round(supplier_df['小计价税(结算)'].sum(), 2),
            '记录数': len(supplier_df)
        }
    
    def get_supplier_info(self, supplier_name, grouped_data):
        if supplier_name not in grouped_data:
            raise ValueError(f"供应商不存在: {supplier_name}")
        
        supplier_df = grouped_data[supplier_name]
        summary = self.calculate_summary(supplier_df)
        
        return {
            'supplier_name': supplier_name,
            'summary': summary,
            'details': supplier_df.to_dict('records')
        }
```

### 3.5 utils/excel_generator.py
```python
import os
import zipfile
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill

class ExcelGenerator:
    def __init__(self, hotel_name, date_range):
        self.hotel_name = hotel_name
        self.date_range = date_range
    
    def _create_header_styles(self):
        title_font = Font(name='宋体', size=12, bold=True)
        label_font = Font(name='宋体', size=11)
        header_font = Font(name='宋体', size=11, bold=True)
        
        center_align = Alignment(horizontal='center', vertical='center')
        
        return {
            'title_font': title_font,
            'label_font': label_font,
            'header_font': header_font,
            'center_align': center_align
        }
    
    def _format_number(self, value):
        if pd.isna(value):
            return ''
        if isinstance(value, float):
            return round(value, 2)
        return value
    
    def _format_date(self, value):
        if pd.isna(value):
            return ''
        if isinstance(value, str):
            return value
        return value.strftime('%Y-%m-%d')
    
    def _format_tax_rate(self, value):
        if pd.isna(value):
            return ''
        if isinstance(value, (int, float)):
            return f"{int(value * 100)}%"
        return value
    
    def create_supplier_file(self, supplier_name, summary, details, output_dir):
        from openpyxl import Workbook
        import pandas as pd
        
        wb = Workbook()
        ws = wb.active
        
        styles = self._create_header_styles()
        
        ws['F1'] = self.hotel_name
        ws['F1'].font = styles['title_font']
        ws['F1'].alignment = styles['center_align']
        
        ws['F2'] = '供货明细表'
        ws['F2'].font = styles['header_font']
        ws['F2'].alignment = styles['center_align']
        
        ws['A3'] = '供应商名称：'
        ws['A3'].font = styles['label_font']
        ws['B3'] = supplier_name
        ws['B3'].font = styles['label_font']
        
        ws['C3'] = '小计金额(结算)：'
        ws['C3'].font = styles['label_font']
        ws['D3'] = summary['小计金额(结算)']
        ws['D3'].font = Font(name='Arial', size=11)
        
        ws['A4'] = '对账周期：'
        ws['A4'].font = styles['label_font']
        ws['B4'] = self.date_range
        ws['B4'].font = styles['label_font']
        
        ws['C4'] = '税额(结算)：'
        ws['C4'].font = styles['label_font']
        ws['D4'] = summary['税额(结算)']
        ws['D4'].font = Font(name='Arial', size=11)
        
        ws['C5'] = '小计价税(结算)：'
        ws['C5'].font = styles['label_font']
        ws['D5'] = summary['小计价税(结算)']
        ws['D5'].font = Font(name='Arial', size=11)
        
        headers = ['收货日期', '订单号', '商品名称', '实收数量', '基本单位',
                   '单价(结算)', '小计金额(结算)', '税额(结算)', '小计价税(结算)',
                   '部门', '税率', '供应商/备用金报销账户', '商品分类']
        
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=6, column=col, value=header)
            cell.font = styles['header_font']
            cell.alignment = Alignment(horizontal='center')
            cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
        
        for row, record in enumerate(details, start=7):
            ws.cell(row=row, column=1, value=self._format_date(record.get('收货日期')))
            ws.cell(row=row, column=2, value=record.get('订单号', ''))
            ws.cell(row=row, column=3, value=record.get('商品名称', ''))
            ws.cell(row=row, column=4, value=self._format_number(record.get('实收数量')))
            ws.cell(row=row, column=5, value=record.get('基本单位', ''))
            ws.cell(row=row, column=6, value=self._format_number(record.get('单价(结算)')))
            ws.cell(row=row, column=7, value=self._format_number(record.get('小计金额(结算)')))
            ws.cell(row=row, column=8, value=self._format_number(record.get('税额(结算)')))
            ws.cell(row=row, column=9, value=self._format_number(record.get('小计价税(结算)')))
            ws.cell(row=row, column=10, value=record.get('部门', ''))
            ws.cell(row=row, column=11, value=self._format_tax_rate(record.get('税率')))
            ws.cell(row=row, column=12, value=record.get('供应商/备用金报销账户', ''))
            ws.cell(row=row, column=13, value=record.get('商品分类', ''))
        
        for col in range(1, 14):
            ws.column_dimensions[chr(64 + col)].width = 15
        
        date_str = self.date_range.split(' 至 ')[0]
        date_str = date_str.replace('-', '')
        safe_supplier_name = ''.join(c for c in supplier_name if c.isalnum() or c in (' ', '-', '_')).strip()
        if not safe_supplier_name:
            safe_supplier_name = 'Unknown'
        
        filename = f"{date_str}-{safe_supplier_name}.xlsx"
        filepath = os.path.join(output_dir, filename)
        wb.save(filepath)
        
        return filepath
    
    def create_multi_sheet_file(self, grouped_data, output_dir):
        from openpyxl import Workbook
        import pandas as pd
        
        wb = Workbook()
        wb.remove(wb.active)
        
        for supplier_name, supplier_df in grouped_data.items():
            sheet_name = supplier_name[:31]
            ws = wb.create_sheet(title=sheet_name)
            
            styles = self._create_header_styles()
            
            ws['F1'] = self.hotel_name
            ws['F1'].font = styles['title_font']
            ws['F1'].alignment = styles['center_align']
            
            ws['F2'] = '供货明细表'
            ws['F2'].font = styles['header_font']
            ws['F2'].alignment = styles['center_align']
            
            summary = {
                '小计金额(结算)': round(supplier_df['小计金额(结算)'].sum(), 2),
                '税额(结算)': round(supplier_df['税额(结算)'].sum(), 2),
                '小计价税(结算)': round(supplier_df['小计价税(结算)'].sum(), 2),
                '记录数': len(supplier_df)
            }
            
            ws['A3'] = '供应商名称：'
            ws['A3'].font = styles['label_font']
            ws['B3'] = supplier_name
            ws['B3'].font = styles['label_font']
            
            ws['C3'] = '小计金额(结算)：'
            ws['C3'].font = styles['label_font']
            ws['D3'] = summary['小计金额(结算)']
            ws['D3'].font = Font(name='Arial', size=11)
            
            ws['A4'] = '对账周期：'
            ws['A4'].font = styles['label_font']
            ws['B4'] = self.date_range
            ws['B4'].font = styles['label_font']
            
            ws['C4'] = '税额(结算)：'
            ws['C4'].font = styles['label_font']
            ws['D4'] = summary['税额(结算)']
            ws['D4'].font = Font(name='Arial', size=11)
            
            ws['C5'] = '小计价税(结算)：'
            ws['C5'].font = styles['label_font']
            ws['D5'] = summary['小计价税(结算)']
            ws['D5'].font = Font(name='Arial', size=11)
            
            headers = ['收货日期', '订单号', '商品名称', '实收数量', '基本单位',
                       '单价(结算)', '小计金额(结算)', '税额(结算)', '小计价税(结算)',
                       '部门', '税率', '供应商/备用金报销账户', '商品分类']
            
            for col, header in enumerate(headers, start=1):
                cell = ws.cell(row=6, column=col, value=header)
                cell.font = styles['header_font']
                cell.alignment = Alignment(horizontal='center')
                cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
            
            for row_idx, (idx, record) in enumerate(supplier_df.iterrows(), start=7):
                ws.cell(row=row_idx, column=1, value=self._format_date(record.get('收货日期')))
                ws.cell(row=row_idx, column=2, value=record.get('订单号', ''))
                ws.cell(row=row_idx, column=3, value=record.get('商品名称', ''))
                ws.cell(row=row_idx, column=4, value=self._format_number(record.get('实收数量')))
                ws.cell(row=row_idx, column=5, value=record.get('基本单位', ''))
                ws.cell(row=row_idx, column=6, value=self._format_number(record.get('单价(结算)')))
                ws.cell(row=row_idx, column=7, value=self._format_number(record.get('小计金额(结算)')))
                ws.cell(row=row_idx, column=8, value=self._format_number(record.get('税额(结算)')))
                ws.cell(row=row_idx, column=9, value=self._format_number(record.get('小计价税(结算)')))
                ws.cell(row=row_idx, column=10, value=record.get('部门', ''))
                ws.cell(row=row_idx, column=11, value=self._format_tax_rate(record.get('税率')))
                ws.cell(row=row_idx, column=12, value=record.get('供应商/备用金报销账户', ''))
                ws.cell(row=row_idx, column=13, value=record.get('商品分类', ''))
            
            for col in range(1, 14):
                ws.column_dimensions[chr(64 + col)].width = 15
        
        date_str = self.date_range.split(' 至 ')[0]
        date_str = date_str.replace('-', '')
        filename = f"汇总-所有供应商-{date_str}.xlsx"
        filepath = os.path.join(output_dir, filename)
        wb.save(filepath)
        
        return filepath
    
    def create_zip_archive(self, file_paths, output_dir, session_id):
        zip_filename = f"{session_id}.zip"
        zip_filepath = os.path.join(output_dir, zip_filename)
        
        with zipfile.ZipFile(zip_filepath, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for file_path in file_paths:
                if os.path.exists(file_path):
                    zipf.write(file_path, os.path.basename(file_path))
        
        return zip_filepath
```

### 3.6 utils/file_cleaner.py
```python
import os
import shutil
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from utils.logger import task_logger

class FileCleaner:
    def __init__(self, app):
        self.app = app
        self.scheduler = BackgroundScheduler(timezone='Asia/Shanghai')
        
    def start(self):
        self.scheduler.add_job(
            self.clean_old_files,
            'interval',
            hours=1,
            id='file_cleaner',
            replace_existing=True
        )
        self.scheduler.start()
        task_logger.info("文件清理器已启动")
        
    def stop(self):
        self.scheduler.shutdown()
        task_logger.info("文件清理器已停止")
    
    def clean_old_files(self):
        now = datetime.now()
        cutoff_time = now - timedelta(hours=self.app.config['FILE_CLEANUP_HOURS'])
        
        self._clean_directory(self.app.config['UPLOAD_FOLDER'], cutoff_time, 'uploads')
        self._clean_directory(self.app.config['OUTPUT_FOLDER'], cutoff_time, 'outputs')
        
        task_logger.info(f"文件清理完成，截止时间：{cutoff_time}")
    
    def _clean_directory(self, directory, cutoff_time, dir_name):
        if not os.path.exists(directory):
            return
        
        cleaned_count = 0
        for item in os.listdir(directory):
            item_path = os.path.join(directory, item)
            item_time = datetime.fromtimestamp(os.path.getmtime(item_path))
            
            if item_time < cutoff_time:
                try:
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                    else:
                        os.remove(item_path)
                    cleaned_count += 1
                    task_logger.info(f"已删除过期{dir_name}文件：{item}")
                except Exception as e:
                    task_logger.error(f"删除文件失败：{item_path}，错误：{e}")
        
        task_logger.info(f"{dir_name}目录清理完成，共删除{cleaned_count}个文件/文件夹")
```

---

## ⚡ 第四阶段：创建任务模块

### 4.1 tasks/__init__.py
```python
from celery import Celery
from config import config

def make_celery(app):
    celery = Celery(
        app.import_name,
        broker=app.config['CELERY_BROKER_URL'],
        backend=app.config['CELERY_RESULT_BACKEND']
    )
    celery.conf.update(
        task_serializer='json',
        accept_content=['json'],
        result_serializer='json',
        timezone='Asia/Shanghai',
        enable_utc=True,
    )
    
    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    
    celery.Task = ContextTask
    return celery

celery = Celery('tasks')
```

### 4.2 tasks/processing_task.py
```python
from celery import current_task
from tasks import celery
from utils.excel_parser import ExcelParser
from utils.data_processor import DataProcessor
from utils.excel_generator import ExcelGenerator
from utils.logger import log_processing, log_error
import os
import traceback

@celery.task(bind=True)
def process_receipt_task(self, session_id, file_path, hotel_name, output_mode):
    try:
        log_processing(session_id, hotel_name, os.path.basename(file_path), 'started', '开始处理')
        
        current_task.update_state(
            state='PROGRESS',
            meta={'current': 0, 'total': 100, 'status': '正在解析文件...'}
        )
        
        parser = ExcelParser(file_path)
        df = parser.parse_receipt()
        date_range = parser.get_date_range()
        suppliers = parser.get_suppliers()
        
        log_processing(session_id, hotel_name, os.path.basename(file_path), 'parsed', 
                       f'解析完成，共{len(df)}条记录，{len(suppliers)}个供应商')
        
        current_task.update_state(
            state='PROGRESS',
            meta={'current': 30, 'total': 100, 'status': '正在处理数据...'}
        )
        
        processor = DataProcessor(df, hotel_name)
        grouped_data = processor.group_by_supplier()
        
        log_processing(session_id, hotel_name, os.path.basename(file_path), 'processed', '数据分组完成')
        
        current_task.update_state(
            state='PROGRESS',
            meta={'current': 50, 'total': 100, 'status': '正在生成Excel文件...'}
        )
        
        generator = ExcelGenerator(hotel_name, date_range)
        output_dir = os.path.join(celery.conf['OUTPUT_FOLDER'], session_id)
        os.makedirs(output_dir, exist_ok=True)
        
        results = {
            'files': [],
            'zip_file': None,
            'summary': {
                'hotel_name': hotel_name,
                'date_range': date_range,
                'supplier_count': len(suppliers),
                'total_records': len(df)
            }
        }
        
        if output_mode in ['single', 'both']:
            for idx, (supplier_name, supplier_df) in enumerate(grouped_data.items()):
                summary = processor.calculate_summary(supplier_df)
                file_path = generator.create_supplier_file(supplier_name, summary, supplier_df.to_dict('records'), output_dir)
                results['files'].append({
                    'supplier_name': supplier_name,
                    'file_path': file_path,
                    'file_name': os.path.basename(file_path),
                    'file_size': os.path.getsize(file_path)
                })
                
                progress = 50 + int((idx + 1) / len(suppliers) * 25)
                current_task.update_state(
                    state='PROGRESS',
                    meta={'current': progress, 'total': 100, 'status': f'正在生成供应商文件 {idx + 1}/{len(suppliers)}...'}
                )
        
        if output_mode in ['multi', 'both']:
            file_path = generator.create_multi_sheet_file(grouped_data, output_dir)
            results['files'].append({
                'supplier_name': '全部供应商汇总',
                'file_path': file_path,
                'file_name': os.path.basename(file_path),
                'file_size': os.path.getsize(file_path)
            })
        
        current_task.update_state(
            state='PROGRESS',
            meta={'current': 85, 'total': 100, 'status': '正在创建压缩包...'}
        )
        
        if output_mode == 'single' or output_mode == 'both':
            file_paths = [f['file_path'] for f in results['files'] if '汇总' not in f['file_name']]
            zip_path = generator.create_zip_archive(file_paths, output_dir, session_id)
            results['zip_file'] = os.path.basename(zip_path)
        
        current_task.update_state(
            state='PROGRESS',
            meta={'current': 95, 'total': 100, 'status': '正在清理临时文件...'}
        )
        
        if os.path.exists(file_path):
            os.remove(file_path)
        
        log_processing(session_id, hotel_name, os.path.basename(file_path), 'completed', 
                       f'处理完成，共生成{len(results["files"])}个文件')
        
        current_task.update_state(
            state='SUCCESS',
            meta={'current': 100, 'total': 100, 'status': '处理完成'}
        )
        
        return results
        
    except Exception as e:
        error_message = str(e)
        error_traceback = traceback.format_exc()
        log_error(session_id, type(e).__name__, error_message, error_traceback)
        
        current_task.update_state(
            state='FAILURE',
            meta={
                'current': 0,
                'total': 100,
                'status': '处理失败',
                'error': {
                    'type': type(e).__name__,
                    'message': error_message,
                    'traceback': error_traceback
                }
            }
        )
        
        raise
```

---

## 🌐 第五阶段：创建Flask主应用

### 5.1 celery_app.py
```python
from flask import Flask
from tasks import make_celery
from config import config
from utils.file_cleaner import FileCleaner

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    celery = make_celery(app)
    
    file_cleaner = FileCleaner(app)
    file_cleaner.start()
    
    return app, celery, file_cleaner
```

### 5.2 app.py
```python
from flask import Flask, render_template, request, jsonify, send_file
from celery.result import AsyncResult
from tasks.processing_task import process_receipt_task
from utils.logger import log_processing, log_error
import uuid
import os

app = Flask(__name__)
app.config.from_pyfile('config.py')

from celery_app import create_app
app, celery, file_cleaner = create_app()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload():
    try:
        if 'file' not in request.files:
            return jsonify({'error': '没有上传文件'}), 400
        
        file = request.files['file']
        hotel_name = request.form.get('hotel_name', '').strip()
        output_mode = request.form.get('output_mode', 'single')
        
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
        
        task = process_receipt_task.delay(session_id, file_path, hotel_name, output_mode)
        
        return jsonify({
            'success': True,
            'session_id': session_id,
            'task_id': task.id
        })
        
    except Exception as e:
        log_error(session_id, type(e).__name__, str(e)) if 'session_id' in locals() else None
        return jsonify({'error': str(e)}), 500

@app.route('/status/<task_id>')
def task_status(task_id):
    task = AsyncResult(task_id, app=celery)
    
    if task.state == 'PENDING':
        response = {'state': 'PENDING', 'status': '任务等待中...'}
    elif task.state == 'PROGRESS':
        response = {
            'state': 'PROGRESS',
            'current': task.info.get('current', 0),
            'total': task.info.get('total', 100),
            'status': task.info.get('status', '')
        }
    elif task.state == 'SUCCESS':
        response = {'state': 'SUCCESS', 'result': task.result}
    elif task.state == 'FAILURE':
        response = {
            'state': 'FAILURE',
            'error': task.info.get('error', '处理失败')
        }
    
    return jsonify(response)

@app.route('/result/<session_id>')
def result(session_id):
    return render_template('result.html', session_id=session_id)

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

@app.route('/error/<session_id>')
def error_report(session_id):
    return render_template('error_report.html', session_id=session_id)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
```

---

## 🎨 第六阶段：创建前端模板

### 6.1 templates/base.html
```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}收货明细处理系统{% endblock %}</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">
    {% block extra_css %}{% endblock %}
</head>
<body>
    <nav class="navbar navbar-expand-lg navbar-dark bg-primary">
        <div class="container">
            <a class="navbar-brand" href="/">收货明细处理系统</a>
        </div>
    </nav>
    
    <div class="container mt-4">
        {% block content %}{% endblock %}
    </div>
    
    <footer class="footer mt-5 py-3 bg-light">
        <div class="container text-center">
            <p class="text-muted mb-0">&copy; 2025 收货明细处理系统</p>
        </div>
    </footer>
    
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <script src="{{ url_for('static', filename='js/main.js') }}"></script>
    {% block extra_js %}{% endblock %}
</body>
</html>
```

### 6.2 templates/index.html
```html
{% extends "base.html" %}

{% block title %}上传收货明细 - 收货明细处理系统{% endblock %}

{% block content %}
<div class="row justify-content-center">
    <div class="col-md-8">
        <div class="card">
            <div class="card-header">
                <h4 class="mb-0">上传收货明细文件</h4>
            </div>
            <div class="card-body">
                <form id="uploadForm">
                    <div class="mb-3">
                        <label for="hotelName" class="form-label">酒店名称 <span class="text-danger">*</span></label>
                        <input type="text" class="form-control" id="hotelName" name="hotel_name" required placeholder="请输入酒店名称">
                    </div>
                    
                    <div class="mb-3">
                        <label class="form-label">输出方式 <span class="text-danger">*</span></label>
                        <div class="form-check">
                            <input class="form-check-input" type="radio" name="output_mode" id="modeSingle" value="single" checked>
                            <label class="form-check-label" for="modeSingle">
                                每个供应商一个独立文件
                            </label>
                        </div>
                        <div class="form-check">
                            <input class="form-check-input" type="radio" name="output_mode" id="modeMulti" value="multi">
                            <label class="form-check-label" for="modeMulti">
                                单个文件，每个供应商一个工作表
                            </label>
                        </div>
                        <div class="form-check">
                            <input class="form-check-input" type="radio" name="output_mode" id="modeBoth" value="both">
                            <label class="form-check-label" for="modeBoth">
                                两种格式都生成
                            </label>
                        </div>
                    </div>
                    
                    <div class="mb-3">
                        <label for="fileInput" class="form-label">选择文件 <span class="text-danger">*</span></label>
                        <input type="file" class="form-control" id="fileInput" name="file" required accept=".xlsx,.xls">
                        <div class="form-text">支持 .xlsx 或 .xls 格式，最大 50MB</div>
                    </div>
                    
                    <div id="progressSection" class="mb-3" style="display: none;">
                        <label class="form-label">处理进度</label>
                        <div class="progress">
                            <div id="progressBar" class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 0%"></div>
                        </div>
                        <div id="progressText" class="text-muted small mt-1"></div>
                    </div>
                    
                    <button type="submit" class="btn btn-primary" id="submitBtn">
                        <span class="spinner-border spinner-border-sm d-none" id="btnSpinner"></span>
                        <span id="btnText">开始处理</span>
                    </button>
                </form>
            </div>
        </div>
    </div>
</div>

<div class="modal fade" id="resultModal" tabindex="-1">
    <div class="modal-dialog modal-lg">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title">处理结果</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
            </div>
            <div class="modal-body" id="resultContent">
            </div>
            <div class="modal-footer">
                <a href="/" class="btn btn-secondary">返回首页</a>
                <a id="downloadZipBtn" href="#" class="btn btn-primary" style="display: none;">下载ZIP压缩包</a>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block extra_js %}
<script>
document.addEventListener('DOMContentLoaded', function() {
    const uploadForm = document.getElementById('uploadForm');
    const progressSection = document.getElementById('progressSection');
    const progressBar = document.getElementById('progressBar');
    const progressText = document.getElementById('progressText');
    const submitBtn = document.getElementById('submitBtn');
    const btnSpinner = document.getElementById('btnSpinner');
    const btnText = document.getElementById('btnText');
    const resultModal = new bootstrap.Modal(document.getElementById('resultModal'));
    const resultContent = document.getElementById('resultContent');
    const downloadZipBtn = document.getElementById('downloadZipBtn');
    
    let currentTaskId = null;
    let currentSessionId = null;
    let pollInterval = null;
    
    uploadForm.addEventListener('submit', async function(e) {
        e.preventDefault();
        
        const formData = new FormData(uploadForm);
        const hotelName = document.getElementById('hotelName').value.trim();
        const file = document.getElementById('fileInput').files[0];
        
        if (!hotelName) {
            alert('请输入酒店名称');
            return;
        }
        
        if (!file) {
            alert('请选择文件');
            return;
        }
        
        submitBtn.disabled = true;
        btnSpinner.classList.remove('d-none');
        btnText.textContent = '上传中...';
        progressSection.style.display = 'block';
        progressBar.style.width = '0%';
        progressText.textContent = '正在上传文件...';
        
        try {
            const response = await fetch('/upload', {
                method: 'POST',
                body: formData
            });
            
            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.error || '上传失败');
            }
            
            currentTaskId = data.task_id;
            currentSessionId = data.session_id;
            
            btnText.textContent = '处理中...';
            startPolling();
            
        } catch (error) {
            alert(error.message);
            submitBtn.disabled = false;
            btnSpinner.classList.add('d-none');
            btnText.textContent = '开始处理';
            progressSection.style.display = 'none';
        }
    });
    
    function startPolling() {
        pollInterval = setInterval(async function() {
            try {
                const response = await fetch(`/status/${currentTaskId}`);
                const data = await response.json();
                
                if (data.state === 'PROGRESS') {
                    const progress = data.current;
                    const total = data.total;
                    const percentage = Math.round((progress / total) * 100);
                    
                    progressBar.style.width = percentage + '%';
                    progressText.textContent = data.status;
                    
                } else if (data.state === 'SUCCESS') {
                    clearInterval(pollInterval);
                    showSuccessResult(data.result);
                    
                } else if (data.state === 'FAILURE') {
                    clearInterval(pollInterval);
                    showErrorResult(data.error);
                }
            } catch (error) {
                console.error('查询任务状态失败:', error);
            }
        }, 2000);
    }
    
    function showSuccessResult(result) {
        submitBtn.disabled = false;
        btnSpinner.classList.add('d-none');
        btnText.textContent = '开始处理';
        progressBar.style.width = '100%';
        progressText.textContent = '处理完成！';
        
        let html = `
            <div class="alert alert-success">
                <h5 class="alert-heading">处理成功！</h5>
                <p class="mb-0">共生成 ${result.files.length} 个文件</p>
            </div>
            
            <div class="mb-3">
                <strong>酒店名称：</strong> ${result.summary.hotel_name}<br>
                <strong>对账周期：</strong> ${result.summary.date_range}<br>
                <strong>供应商数量：</strong> ${result.summary.supplier_count}<br>
                <strong>总记录数：</strong> ${result.summary.total_records}
            </div>
            
            <h6>文件列表：</h6>
            <div class="list-group">
        `;
        
        result.files.forEach(file => {
            const fileSize = (file.file_size / 1024).toFixed(2) + ' KB';
            html += `
                <a href="/download/${currentSessionId}/${file.file_name}" class="list-group-item list-group-item-action d-flex justify-content-between align-items-center">
                    <div>
                        <div class="fw-bold">${file.supplier_name}</div>
                        <small class="text-muted">${file.file_name}</small>
                    </div>
                    <span class="badge bg-secondary">${fileSize}</span>
                </a>
            `;
        });
        
        html += '</div>';
        
        resultContent.innerHTML = html;
        
        if (result.zip_file) {
            downloadZipBtn.href = `/download/zip/${currentSessionId}`;
            downloadZipBtn.style.display = 'inline-block';
        }
        
        resultModal.show();
    }
    
    function showErrorResult(error) {
        submitBtn.disabled = false;
        btnSpinner.classList.add('d-none');
        btnText.textContent = '开始处理';
        progressBar.classList.remove('progress-bar-animated');
        progressBar.classList.add('bg-danger');
        progressText.textContent = '处理失败！';
        
        let html = `
            <div class="alert alert-danger">
                <h5 class="alert-heading">处理失败</h5>
                <hr>
                <p class="mb-1"><strong>错误类型：</strong> ${error.type || '未知错误'}</p>
                <p class="mb-0"><strong>错误信息：</strong> ${error.message || '未知错误'}</p>
            </div>
        `;
        
        if (error.traceback) {
            html += `
                <details class="mt-3">
                    <summary class="pointer">查看详细错误信息</summary>
                    <pre class="mt-2 bg-light p-3" style="max-height: 300px; overflow: auto;">${error.traceback}</pre>
                </details>
            `;
        }
        
        resultContent.innerHTML = html;
        downloadZipBtn.style.display = 'none';
        resultModal.show();
    }
});
</script>
{% endblock %}
```

### 6.3 templates/result.html
```html
{% extends "base.html" %}

{% block title %}处理结果 - 收货明细处理系统{% endblock %}

{% block content %}
<div class="row justify-content-center">
    <div class="col-md-10">
        <div class="card">
            <div class="card-header d-flex justify-content-between align-items-center">
                <h4 class="mb-0">处理结果</h4>
                <a href="/" class="btn btn-outline-secondary btn-sm">返回首页</a>
            </div>
            <div class="card-body" id="resultContainer">
                <div class="text-center py-5">
                    <div class="spinner-border text-primary" role="status">
                        <span class="visually-hidden">加载中...</span>
                    </div>
                    <p class="mt-3">正在加载处理结果...</p>
                </div>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block extra_js %}
<script>
document.addEventListener('DOMContentLoaded', function() {
    const sessionId = '{{ session_id }}';
    const resultContainer = document.getElementById('resultContainer');
    
    async function loadResult() {
        try {
            const response = await fetch(`/result/${sessionId}`);
            const html = await response.text();
            
            resultContainer.innerHTML = html;
            
        } catch (error) {
            resultContainer.innerHTML = `
                <div class="alert alert-danger">
                    <h5 class="alert-heading">加载失败</h5>
                    <p class="mb-0">无法加载处理结果，请返回首页重新上传文件。</p>
                </div>
                <div class="text-center mt-3">
                    <a href="/" class="btn btn-primary">返回首页</a>
                </div>
            `;
        }
    }
    
    loadResult();
});
</script>
{% endblock %}
```

### 6.4 templates/task_status.html
```html
{% extends "base.html" %}

{% block title %}任务状态 - 收货明细处理系统{% endblock %}

{% block content %}
<div class="row justify-content-center">
    <div class="col-md-6">
        <div class="card">
            <div class="card-header">
                <h4 class="mb-0">任务状态</h4>
            </div>
            <div class="card-body">
                <div class="text-center py-4">
                    <div class="spinner-border text-primary" role="status">
                        <span class="visually-hidden">处理中...</span>
                    </div>
                    <h5 class="mt-3" id="statusText">正在处理...</h5>
                    <div class="progress mt-3">
                        <div id="progressBar" class="progress-bar progress-bar-striped progress-bar-animated" role="progressbar" style="width: 0%"></div>
                    </div>
                    <p id="progressDetail" class="text-muted small mt-2">准备中...</p>
                </div>
            </div>
            <div class="card-footer text-center">
                <a href="/" class="btn btn-outline-secondary">返回首页</a>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block extra_js %}
<script>
document.addEventListener('DOMContentLoaded', function() {
    const taskId = '{{ task_id }}';
    const sessionId = '{{ session_id }}';
    const statusText = document.getElementById('statusText');
    const progressBar = document.getElementById('progressBar');
    const progressDetail = document.getElementById('progressDetail');
    
    let pollInterval = setInterval(checkStatus, 2000);
    
    async function checkStatus() {
        try {
            const response = await fetch(`/status/${taskId}`);
            const data = await response.json();
            
            if (data.state === 'PROGRESS') {
                const percentage = Math.round((data.current / data.total) * 100);
                progressBar.style.width = percentage + '%';
                statusText.textContent = '正在处理...';
                progressDetail.textContent = data.status;
                
            } else if (data.state === 'SUCCESS') {
                clearInterval(pollInterval);
                progressBar.style.width = '100%';
                progressBar.classList.remove('progress-bar-striped', 'progress-bar-animated');
                progressBar.classList.add('bg-success');
                statusText.textContent = '处理完成！';
                progressDetail.textContent = '即将跳转到结果页面...';
                
                setTimeout(() => {
                    window.location.href = `/result/${sessionId}`;
                }, 2000);
                
            } else if (data.state === 'FAILURE') {
                clearInterval(pollInterval);
                progressBar.style.width = '100%';
                progressBar.classList.remove('progress-bar-striped', 'progress-bar-animated');
                progressBar.classList.add('bg-danger');
                statusText.textContent = '处理失败';
                progressDetail.textContent = data.error?.message || '未知错误';
            }
        } catch (error) {
            console.error('查询任务状态失败:', error);
        }
    }
});
</script>
{% endblock %}
```

### 6.5 templates/error_report.html
```html
{% extends "base.html" %}

{% block title %}错误报告 - 收货明细处理系统{% endblock %}

{% block content %}
<div class="row justify-content-center">
    <div class="col-md-8">
        <div class="card">
            <div class="card-header bg-danger text-white">
                <h4 class="mb-0">错误报告</h4>
            </div>
            <div class="card-body">
                <div class="alert alert-danger">
                    <h5 class="alert-heading">处理过程中发生错误</h5>
                    <hr>
                    <div id="errorContent">
                        <div class="text-center py-5">
                            <div class="spinner-border text-danger" role="status">
                                <span class="visually-hidden">加载中...</span>
                            </div>
                            <p class="mt-3">正在加载错误信息...</p>
                        </div>
                    </div>
                </div>
            </div>
            <div class="card-footer text-center">
                <a href="/" class="btn btn-primary">返回首页</a>
            </div>
        </div>
    </div>
</div>
{% endblock %}

{% block extra_js %}
<script>
document.addEventListener('DOMContentLoaded', function() {
    const sessionId = '{{ session_id }}';
    const errorContent = document.getElementById('errorContent');
    
    async function loadError() {
        try {
            const response = await fetch(`/api/error/${sessionId}`);
            if (response.ok) {
                const data = await response.json();
                
                let html = `
                    <p class="mb-1"><strong>会话ID：</strong> ${sessionId}</p>
                    <p class="mb-1"><strong>错误类型：</strong> ${data.error_type || '未知错误'}</p>
                    <p class="mb-3"><strong>错误信息：</strong> ${data.error_message || '未知错误'}</p>
                `;
                
                if (data.traceback) {
                    html += `
                        <details>
                            <summary class="pointer">查看详细错误信息</summary>
                            <pre class="mt-2 bg-light p-3" style="max-height: 400px; overflow: auto;">${data.traceback}</pre>
                        </details>
                    `;
                }
                
                errorContent.innerHTML = html;
            } else {
                errorContent.innerHTML = '<p class="mb-0">无法加载错误信息，请检查日志文件。</p>';
            }
        } catch (error) {
            errorContent.innerHTML = '<p class="mb-0">加载错误信息失败，请检查日志文件。</p>';
        }
    }
    
    loadError();
});
</script>
{% endblock %}
```

---

## 🎨 第七阶段：创建前端资源

### 7.1 static/css/style.css
```css
body {
    background-color: #f8f9fa;
}

.navbar-brand {
    font-weight: bold;
}

.card {
    box-shadow: 0 0.125rem 0.25rem rgba(0, 0, 0, 0.075);
    border: 1px solid rgba(0, 0, 0, 0.125);
}

.card-header {
    background-color: #fff;
    border-bottom: 2px solid #dee2e6;
    font-weight: 600;
}

.btn {
    padding: 0.5rem 1rem;
    font-weight: 500;
}

.progress {
    height: 25px;
    border-radius: 0.25rem;
}

.progress-bar {
    line-height: 25px;
}

.list-group-item {
    border: 1px solid #dee2e6;
    margin-bottom: 0.5rem;
    border-radius: 0.25rem !important;
}

.list-group-item:hover {
    background-color: #f8f9fa;
}

.badge {
    padding: 0.35em 0.65em;
    font-size: 0.75em;
    font-weight: 600;
}

details {
    border: 1px solid #dee2e6;
    border-radius: 0.25rem;
    padding: 0.5rem;
}

details summary {
    cursor: pointer;
    font-weight: 500;
    padding: 0.5rem;
    margin: -0.5rem;
}

details summary:hover {
    background-color: #f8f9fa;
    border-radius: 0.25rem;
}

pre {
    font-size: 0.875rem;
    border-radius: 0.25rem;
}

.footer {
    margin-top: 3rem;
    padding-top: 1.5rem;
    padding-bottom: 1.5rem;
}

.spinner-border-sm {
    width: 1rem;
    height: 1rem;
}

.pointer {
    cursor: pointer;
}
```

### 7.2 static/js/main.js
```javascript
class TaskMonitor {
    constructor(taskId, onProgress, onSuccess, onError) {
        this.taskId = taskId;
        this.onProgress = onProgress;
        this.onSuccess = onSuccess;
        this.onError = onError;
        this.pollInterval = null;
    }
    
    start() {
        this.poll();
        this.pollInterval = setInterval(() => this.poll(), 2000);
    }
    
    async poll() {
        try {
            const response = await fetch(`/status/${this.taskId}`);
            const data = await response.json();
            
            if (data.state === 'PENDING') {
                this.onProgress(0, 100, '任务等待中...');
            } else if (data.state === 'PROGRESS') {
                this.onProgress(data.current, data.total, data.status);
            } else if (data.state === 'SUCCESS') {
                this.stop();
                this.onSuccess(data.result);
            } else if (data.state === 'FAILURE') {
                this.stop();
                this.onError(data.error);
            }
        } catch (error) {
            console.error('查询任务状态失败:', error);
        }
    }
    
    stop() {
        if (this.pollInterval) {
            clearInterval(this.pollInterval);
            this.pollInterval = null;
        }
    }
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
}

function showNotification(message, type = 'success') {
    const alertClass = type === 'success' ? 'alert-success' : 'alert-danger';
    const alertHtml = `
        <div class="alert ${alertClass} alert-dismissible fade show position-fixed" 
             style="top: 20px; right: 20px; z-index: 9999; min-width: 300px;" 
             role="alert">
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        </div>
    `;
    
    document.body.insertAdjacentHTML('beforeend', alertHtml);
    
    setTimeout(() => {
        const alert = document.querySelector('.alert:last-child');
        if (alert) {
            alert.remove();
        }
    }, 5000);
}

function validateExcelFile(file) {
    const validExtensions = ['.xlsx', '.xls'];
    const fileExtension = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();
    
    if (!validExtensions.includes(fileExtension)) {
        return {
            valid: false,
            message: '不支持的文件格式，请上传.xlsx或.xls文件'
        };
    }
    
    const maxSize = 50 * 1024 * 1024; // 50MB
    if (file.size > maxSize) {
        return {
            valid: false,
            message: `文件过大，最大支持50MB，当前文件大小：${formatFileSize(file.size)}`
        };
    }
    
    return { valid: true };
}
```

---

## 🚀 第八阶段：部署和运行

### 8.1 start.sh
```bash
#!/bin/bash

echo "=== 启动收货明细处理系统 ==="

# 创建必要的目录
mkdir -p uploads outputs logs

# 检查Redis是否运行
echo "检查Redis服务..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "Redis未运行，正在启动..."
    brew services start redis
    sleep 2
    if ! redis-cli ping > /dev/null 2>&1; then
        echo "错误: Redis启动失败"
        exit 1
    fi
fi
echo "Redis运行正常"

# 启动Celery Worker
echo "启动Celery Worker..."
celery -A tasks.processing_task worker --loglevel=info --concurrency=$(nproc) &
CELERY_PID=$!
echo "Celery Worker PID: $CELERY_PID"

# 启动Flask应用
echo "启动Flask应用..."
python app.py &
FLASK_PID=$!
echo "Flask应用 PID: $FLASK_PID"

echo ""
echo "=== 所有服务已启动 ==="
echo "Flask应用地址: http://localhost:5000"
echo "Celery Worker PID: $FLASK_PID"
echo "Flask PID: $FLASK_PID"
echo ""
echo "按 Ctrl+C 停止所有服务"

# 捕获退出信号
trap cleanup SIGINT SIGTERM

function cleanup() {
    echo ""
    echo "正在停止所有服务..."
    kill $CELERY_PID $FLASK_PID 2>/dev/null
    wait $CELERY_PID $FLASK_PID 2>/dev/null
    echo "所有服务已停止"
    exit 0
}

# 等待
wait
```

### 8.2 README.md
```markdown
# 收货明细处理系统

一个基于Flask的Web应用，用于处理收货明细Excel文件，按供应商分组并生成标准格式的对账单。

## 功能特性

- 支持上传Excel收货明细文件（.xlsx, .xls）
- 按供应商自动分组整理数据
- 支持三种输出方式：
  - 每个供应商一个独立文件
  - 单个文件，每个供应商一个工作表
  - 两种格式都生成
- 自定义酒店名称
- 自动计算汇总数据（小计金额、税额、小计价税）
- 支持批量下载（ZIP压缩包）
- 异步处理，支持多用户并发
- 自动清理过期文件（1小时）
- 详细的处理日志和错误报告

## 技术栈

- **后端**: Flask 3.0
- **任务队列**: Celery 5.3
- **消息代理**: Redis 7.0
- **定时任务**: APScheduler 3.10
- **数据处理**: pandas 2.3
- **Excel处理**: openpyxl 3.1
- **前端**: Bootstrap 5.3

## 安装步骤

### 1. 克隆项目

```bash
cd /path/to/your/workspace
```

### 2. 安装Python依赖

```bash
pip install -r requirements.txt
```

### 3. 启动Redis服务

```bash
# macOS
brew install redis
brew services start redis

# 验证Redis运行
redis-cli ping  # 应该返回 PONG
```

### 4. 创建必要的目录

```bash
mkdir -p uploads outputs logs
```

### 5. 启动应用

```bash
# 方法1: 使用启动脚本（推荐）
chmod +x start.sh
./start.sh

# 方法2: 手动启动

# 终端1: 启动Celery Worker
celery -A tasks.processing_task worker --loglevel=info --concurrency=$(nproc)

# 终端2: 启动Flask应用
python app.py
```

### 6. 访问应用

打开浏览器访问: http://localhost:5000

## 使用说明

### 1. 上传文件

1. 输入酒店名称（必填）
2. 选择输出方式
3. 选择要处理的Excel文件
4. 点击"开始处理"按钮

### 2. 查看进度

系统会实时显示处理进度，包括：
- 文件解析
- 数据处理
- Excel生成
- 压缩包创建

### 3. 下载结果

处理完成后，可以：
- 单独下载每个供应商的文件
- 下载ZIP压缩包（包含所有文件）

## 项目结构

```
bldbuy_recon_tools_Flask/
├── app.py                      # Flask主应用
├── celery_app.py               # Celery配置
├── config.py                   # 配置文件
├── requirements.txt            # Python依赖
├── start.sh                    # 启动脚本
├── utils/                      # 工具模块
│   ├── excel_parser.py        # Excel解析
│   ├── data_processor.py      # 数据处理
│   ├── excel_generator.py     # Excel生成
│   ├── logger.py              # 日志工具
│   └── file_cleaner.py        # 文件清理
├── tasks/                      # 任务模块
│   └── processing_task.py     # Celery任务
├── templates/                  # 前端模板
│   ├── base.html              # 基础模板
│   ├── index.html             # 上传页面
│   ├── result.html            # 结果页面
│   ├── task_status.html       # 状态页面
│   └── error_report.html      # 错误页面
├── static/                     # 静态资源
│   ├── css/style.css          # 样式文件
│   └── js/main.js             # JavaScript
├── uploads/                    # 上传文件目录
├── outputs/                    # 输出文件目录
├── logs/                       # 日志目录
└── Reference/                  # 参考文件目录
```

## 配置说明

### 环境变量

在 `.env` 文件中配置（可选）：

```bash
FLASK_ENV=development
SECRET_KEY=your-secret-key-here
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

### config.py 配置项

```python
# 文件上传配置
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 最大上传文件大小
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}  # 允许的文件扩展名

# 数据处理配置
DATA_START_ROW = 51  # 数据起始行（0-based）
FILE_CLEANUP_HOURS = 1  # 文件保留时间（小时）

# Celery配置
CELERY_TASK_TIME_LIMIT = 30 * 60  # 任务超时时间（秒）
```

## 日志说明

日志文件存储在 `logs/` 目录：

- `app.log` - 应用日志
- `task.log` - 任务处理日志
- `error.log` - 错误日志

日志文件大小限制为10MB，最多保留5个备份。

## 常见问题

### 1. Redis连接失败

```bash
# 检查Redis是否运行
redis-cli ping

# 如果未运行，启动Redis
brew services start redis
```

### 2. Celery Worker无法启动

```bash
# 检查Celery配置
celery -A tasks.processing_task inspect active

# 查看Celery日志
celery -A tasks.processing_task worker --loglevel=debug
```

### 3. 文件上传失败

- 检查文件大小是否超过50MB
- 检查文件格式是否为.xlsx或.xls
- 检查uploads目录是否有写权限

### 4. 处理速度慢

- 增加Celery Worker数量
- 使用更快的硬件
- 减少文件中的数据量

## 性能优化

### 1. 增加Worker数量

```bash
celery -A tasks.processing_task worker --concurrency=4
```

### 2. 使用生产级配置

```bash
# 设置环境变量
export FLASK_ENV=production

# 使用Gunicorn启动Flask
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

### 3. 使用Redis集群

```python
CELERY_BROKER_URL = 'redis://redis-cluster:6379/0'
CELERY_RESULT_BACKEND = 'redis://redis-cluster:6379/0'
```

## 开发指南

### 运行测试

```bash
pytest tests/
```

### 代码风格

```bash
# 使用black格式化代码
pip install black
black utils/ tasks/ templates/

# 使用flake8检查代码
pip install flake8
flake8 utils/ tasks/
```

## 许可证

MIT License

## 联系方式

如有问题或建议，请提交Issue。
```

---

## 🧪 第九阶段：测试文件（可选）

### 9.1 tests/test_parser.py
```python
import unittest
import os
import pandas as pd
from utils.excel_parser import ExcelParser

class TestExcelParser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_file = '示例收货明细.xlsx'
        if not os.path.exists(cls.test_file):
            cls.skipTest(f"测试文件不存在: {cls.test_file}")
    
    def test_parse_receipt(self):
        parser = ExcelParser(self.test_file)
        df = parser.parse_receipt()
        
        self.assertIsInstance(df, pd.DataFrame)
        self.assertGreater(len(df), 0)
        self.assertIn('收货日期', df.columns)
        self.assertIn('供应商/备用金报销账户', df.columns)
    
    def test_get_date_range(self):
        parser = ExcelParser(self.test_file)
        date_range = parser.get_date_range()
        
        self.assertIsInstance(date_range, str)
        self.assertIn('至', date_range)
    
    def test_get_suppliers(self):
        parser = ExcelParser(self.test_file)
        suppliers = parser.get_suppliers()
        
        self.assertIsInstance(suppliers, list)
        self.assertGreater(len(suppliers), 0)
        self.assertIn('示例供应商有限公司', suppliers)

if __name__ == '__main__':
    unittest.main()
```

### 9.2 tests/test_processor.py
```python
import unittest
import pandas as pd
from utils.data_processor import DataProcessor

class TestDataProcessor(unittest.TestCase):
    def setUp(self):
        data = {
            '收货日期': ['2025-12-01', '2025-12-01', '2025-12-02'],
            '订单号': ['PO001', 'PO002', 'PO003'],
            '商品名称': ['商品A', '商品B', '商品C'],
            '实收数量': [10, 20, 30],
            '基本单位': ['件', '件', '件'],
            '单价(结算)': [100, 200, 300],
            '小计金额(结算)': [1000, 4000, 9000],
            '税额(结算)': [130, 520, 1170],
            '小计价税(结算)': [1130, 4520, 10170],
            '部门': ['采购部', '采购部', '财务部'],
            '税率': [0.13, 0.13, 0.13],
            '供应商/备用金报销账户': ['供应商A', '供应商A', '供应商B'],
            '商品分类': ['食品', '食品', '用品']
        }
        self.df = pd.DataFrame(data)
        self.processor = DataProcessor(self.df, '测试酒店')
    
    def test_group_by_supplier(self):
        grouped = self.processor.group_by_supplier()
        
        self.assertIn('供应商A', grouped)
        self.assertIn('供应商B', grouped)
        self.assertEqual(len(grouped['供应商A']), 2)
        self.assertEqual(len(grouped['供应商B']), 1)
    
    def test_calculate_summary(self):
        supplier_df = self.df[self.df['供应商/备用金报销账户'] == '供应商A']
        summary = self.processor.calculate_summary(supplier_df)
        
        self.assertEqual(summary['小计金额(结算)'], 5000.00)
        self.assertEqual(summary['税额(结算)'], 650.00)
        self.assertEqual(summary['小计价税(结算)'], 5650.00)
        self.assertEqual(summary['记录数'], 2)

if __name__ == '__main__':
    unittest.main()
```

### 9.3 tests/test_generator.py
```python
import unittest
import os
import tempfile
import pandas as pd
from utils.excel_generator import ExcelGenerator

class TestExcelGenerator(unittest.TestCase):
    def setUp(self):
        self.hotel_name = '测试酒店'
        self.date_range = '2025-12-01 至 2025-12-31'
        self.generator = ExcelGenerator(self.hotel_name, self.date_range)
        self.temp_dir = tempfile.mkdtemp()
    
    def tearDown(self):
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
    
    def test_create_supplier_file(self):
        summary = {
            '小计金额(结算)': 1000.00,
            '税额(结算)': 130.00,
            '小计价税(结算)': 1130.00,
            '记录数': 2
        }
        
        details = [
            {
                '收货日期': '2025-12-01',
                '订单号': 'PO001',
                '商品名称': '商品A',
                '实收数量': 10,
                '基本单位': '件',
                '单价(结算)': 100,
                '小计金额(结算)': 1000,
                '税额(结算)': 130,
                '小计价税(结算)': 1130,
                '部门': '采购部',
                '税率': 0.13,
                '供应商/备用金报销账户': '供应商A',
                '商品分类': '食品'
            }
        ]
        
        filepath = self.generator.create_supplier_file('供应商A', summary, details, self.temp_dir)
        
        self.assertTrue(os.path.exists(filepath))
        self.assertTrue(filepath.endswith('.xlsx'))
    
    def test_create_zip_archive(self):
        import zipfile
        
        file_paths = []
        for i in range(3):
            filepath = os.path.join(self.temp_dir, f'test_{i}.txt')
            with open(filepath, 'w') as f:
                f.write(f'content_{i}')
            file_paths.append(filepath)
        
        zip_path = self.generator.create_zip_archive(file_paths, self.temp_dir, 'test_session')
        
        self.assertTrue(os.path.exists(zip_path))
        self.assertTrue(zip_path.endswith('.zip'))
        
        with zipfile.ZipFile(zip_path, 'r') as zf:
            self.assertEqual(len(zf.namelist()), 3)

if __name__ == '__main__':
    unittest.main()
```

---

## 📋 执行清单

### 第一步：环境准备
- [ ] 安装Python依赖
- [ ] 启动Redis服务
- [ ] 创建目录结构

### 第二步：创建配置文件
- [ ] requirements.txt
- [ ] config.py
- [ ] .env.example

### 第三步：创建工具模块
- [ ] utils/__init__.py
- [ ] utils/logger.py
- [ ] utils/excel_parser.py
- [ ] utils/data_processor.py
- [ ] utils/excel_generator.py
- [ ] utils/file_cleaner.py

### 第四步：创建任务模块
- [ ] tasks/__init__.py
- [ ] tasks/processing_task.py

### 第五步：创建主应用
- [ ] celery_app.py
- [ ] app.py

### 第六步：创建前端模板
- [ ] templates/base.html
- [ ] templates/index.html
- [ ] templates/result.html
- [ ] templates/task_status.html
- [ ] templates/error_report.html

### 第七步：创建前端资源
- [ ] static/css/style.css
- [ ] static/js/main.js

### 第八步：创建部署文件
- [ ] start.sh
- [ ] README.md

### 第九步：创建测试文件（可选）
- [ ] tests/test_parser.py
- [ ] tests/test_processor.py
- [ ] tests/test_generator.py

### 第十步：启动和测试
- [ ] 启动Redis
- [ ] 启动Celery Worker
- [ ] 启动Flask应用
- [ ] 测试上传功能
- [ ] 测试下载功能
- [ ] 检查日志

---

## ✅ 验证标准

1. 文件上传成功，进度显示正常
2. 数据解析正确，按供应商分组成功
3. Excel文件生成格式符合参考标准
4. ZIP压缩包下载正常
5. 错误处理完善，错误报告详细
6. 文件自动清理功能正常
7. 多用户并发处理正常
8. 日志记录完整

---

**实施计划完成！准备开始实施。**
