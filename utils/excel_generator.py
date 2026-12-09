import os
import zipfile
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter


class ExcelGenerator:
    def __init__(self, hotel_name, date_range):
        self.hotel_name = hotel_name
        self.date_range = date_range

    def _create_header_styles(self):
        title_font = Font(name='微软雅黑', size=11, bold=True)
        label_font = Font(name='微软雅黑', size=11)
        header_font = Font(name='微软雅黑', size=11, bold=True)
        data_font = Font(name='微软雅黑', size=11)
        total_font = Font(name='微软雅黑', size=11, bold=True)
        center_align = Alignment(horizontal='center', vertical='center')
        return {
            'title_font': title_font,
            'label_font': label_font,
            'header_font': header_font,
            'center_align': center_align,
            'data_font': data_font,
            'total_font': total_font,
        }

    def _format_number(self, value):
        if pd.isna(value):
            return 0
        if isinstance(value, (int, float)):
            return round(float(value), 2)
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

    def _build_data_row(self, record):
        """构建单行数据值列表（用于 ws.append）"""
        return [
            self._format_date(record.get('收货日期')),
            record.get('收货单号', ''),
            record.get('订单号', ''),
            record.get('商品名称', ''),
            self._format_number(record.get('实收数量')),
            record.get('基本单位', ''),
            self._format_number(record.get('单价(结算)')),
            self._format_number(record.get('小计金额(结算)')),
            self._format_number(record.get('税额(结算)')),
            self._format_number(record.get('小计价税(结算)')),
            record.get('部门', ''),
            self._format_tax_rate(record.get('税率')),
            record.get('供应商/备用金报销账户', ''),
            record.get('商品分类', ''),
            record.get('品类', ''),
        ]

    def _apply_sheet_formatting(self, ws, details, summary=None):
        """
        优化的 sheet 格式化：
        1. 用 ws.append() 批量写入数据（每行 1 次 IO 替代原来 15 次）
        2. 用 ws.iter_rows() 批量应用格式
        3. 使用预计算的 summary 避免重复累加
        """
        styles = self._create_header_styles()
        ws.freeze_panes = 'A7'

        headers = ['收货日期', '收货单号', '订单号', '商品名称', '实收数量', '基本单位',
                   '单价(结算)', '小计金额(结算)', '税额(结算)', '小计价税(结算)',
                   '部门', '税率', '供应商/备用金报销账户', '商品分类', '品类']

        # 写表头（第 6 行）
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=6, column=col, value=header)
            cell.font = styles['header_font']
            cell.alignment = styles['center_align']
            cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')

        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )
        return_fill = PatternFill(start_color='FFCCCC', end_color='FFCCCC', fill_type='solid')

        # 阶段 1：批量写入数据（ws.append，每行 1 次操作）
        for record in details:
            row_values = self._build_data_row(record)
            ws.append(row_values)

        # 阶段 2：批量格式化数据区域（rows 7 to 6+len(details)）
        data_start = 7
        data_end = data_start + len(details) - 1
        for row in ws.iter_rows(min_row=data_start, max_row=data_end, min_col=1, max_col=15):
            row_idx = row[0].row
            record = details[row_idx - data_start]
            is_return = record.get('退货标记', False)
            for cell in row:
                cell.font = styles['data_font']
                cell.alignment = styles['center_align']
                cell.border = thin_border
                if is_return:
                    cell.fill = return_fill

        # 阶段 3：合计行
        if summary:
            total_amount = summary.get('小计金额(结算)', 0)
            total_tax = summary.get('税额(结算)', 0)
            total_with_tax = summary.get('小计价税(结算)', 0)
        else:
            # 兜底：从 details 中计算
            total_amount = sum(self._format_number(r.get('小计金额(结算)')) for r in details)
            total_tax = sum(self._format_number(r.get('税额(结算)')) for r in details)
            total_with_tax = sum(self._format_number(r.get('小计价税(结算)')) for r in details)

        total_row_data = ['合计'] + [''] * 6 + [
            round(total_amount, 2), round(total_tax, 2), round(total_with_tax, 2)
        ] + [''] * 5
        ws.append(total_row_data)

        total_row_num = data_end + 1
        for col in range(1, 16):
            cell = ws.cell(row=total_row_num, column=col)
            cell.font = styles['total_font']
            cell.alignment = styles['center_align']
            cell.border = thin_border
            if col == 1:
                cell.value = '合计'

        # 列宽
        col_widths = {'A': 12, 'B': 18, 'C': 18, 'D': 20, 'E': 10, 'F': 10,
                      'G': 12, 'H': 14, 'I': 12, 'J': 14, 'K': 12, 'L': 8,
                      'M': 20, 'N': 8, 'O': 10}
        for col_letter, width in col_widths.items():
            ws.column_dimensions[col_letter].width = width
        ws.column_dimensions['N'].hidden = True

    def create_supplier_file(self, supplier_name, summary, details, output_dir):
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
        ws['D3'].number_format = '#,##0.00'

        ws['A4'] = '对账周期：'
        ws['A4'].font = styles['label_font']
        ws['B4'] = self.date_range
        ws['B4'].font = styles['label_font']

        ws['C4'] = '税额(结算)：'
        ws['C4'].font = styles['label_font']
        ws['D4'] = summary['税额(结算)']
        ws['D4'].font = Font(name='Arial', size=11)
        ws['D4'].number_format = '#,##0.00'

        ws['C5'] = '小计价税(结算)：'
        ws['C5'].font = styles['label_font']
        ws['D5'] = summary['小计价税(结算)']
        ws['D5'].font = Font(name='Arial', size=11)
        ws['D5'].number_format = '#,##0.00'

        self._apply_sheet_formatting(ws, details, summary)

        date_str = self.date_range.split(' 至 ')[0].replace('-', '')[:6]
        safe_supplier_name = ''.join(c for c in supplier_name if c.isalnum() or c in (' ', '-', '_')).strip()
        if not safe_supplier_name:
            safe_supplier_name = 'Unknown'
        filename = f"{date_str}-{safe_supplier_name}.xlsx"
        filepath = os.path.join(output_dir, filename)
        wb.save(filepath)
        return filepath

    def create_supplier_file_by_tax(self, supplier_name, tax_label, summary, details, output_dir):
        wb = Workbook()
        ws = wb.active
        styles = self._create_header_styles()

        ws['F1'] = self.hotel_name
        ws['F1'].font = styles['title_font']
        ws['F1'].alignment = styles['center_align']

        ws['F2'] = f'供货明细表（{tax_label}）'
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
        ws['D3'].number_format = '#,##0.00'

        ws['A4'] = '对账周期：'
        ws['A4'].font = styles['label_font']
        ws['B4'] = self.date_range
        ws['B4'].font = styles['label_font']

        ws['C4'] = '税额(结算)：'
        ws['C4'].font = styles['label_font']
        ws['D4'] = summary['税额(结算)']
        ws['D4'].font = Font(name='Arial', size=11)
        ws['D4'].number_format = '#,##0.00'

        ws['C5'] = '小计价税(结算)：'
        ws['C5'].font = styles['label_font']
        ws['D5'] = summary['小计价税(结算)']
        ws['D5'].font = Font(name='Arial', size=11)
        ws['D5'].number_format = '#,##0.00'

        self._apply_sheet_formatting(ws, details, summary)

        date_str = self.date_range.split(' 至 ')[0].replace('-', '')[:6]
        safe_supplier_name = ''.join(c for c in supplier_name if c.isalnum() or c in (' ', '-', '_')).strip()
        if not safe_supplier_name:
            safe_supplier_name = 'Unknown'
        filename = f"{date_str}-{safe_supplier_name}-{tax_label}.xlsx"
        filepath = os.path.join(output_dir, filename)
        wb.save(filepath)
        return filepath

    def create_multi_sheet_file(self, grouped_data, output_dir):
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
            ws['D3'].number_format = '#,##0.00'

            ws['A4'] = '对账周期：'
            ws['A4'].font = styles['label_font']
            ws['B4'] = self.date_range
            ws['B4'].font = styles['label_font']

            ws['C4'] = '税额(结算)：'
            ws['C4'].font = styles['label_font']
            ws['D4'] = summary['税额(结算)']
            ws['D4'].font = Font(name='Arial', size=11)
            ws['D4'].number_format = '#,##0.00'

            ws['C5'] = '小计价税(结算)：'
            ws['C5'].font = styles['label_font']
            ws['D5'] = summary['小计价税(结算)']
            ws['D5'].font = Font(name='Arial', size=11)
            ws['D5'].number_format = '#,##0.00'

            details = supplier_df.to_dict('records')
            self._apply_sheet_formatting(ws, details, summary)

        date_str = self.date_range.split(' 至 ')[0].replace('-', '')[:6]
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

    def _chinese_number(self, num):
        digits = '零壹贰叁肆伍陆柒捌玖'
        units = ['', '拾', '佰', '仟', '万', '拾', '佰', '仟', '亿']
        num = round(num, 2)
        integer_part = int(num)
        decimal_part = round(num - integer_part, 2)
        integer_str = str(integer_part)
        result = ''
        for i, c in enumerate(integer_str):
            d = int(c)
            pos = len(integer_str) - i - 1
            if d == 0:
                if pos % 4 == 0:
                    result += units[pos]
                elif result and result[-1] != '零' and result[-1] != units[pos % 4 if pos % 4 < len(units) else 0]:
                    result += '零'
            else:
                result += digits[d] + units[pos if pos < len(units) else 0]
        if integer_part > 0:
            result += '元'
        if decimal_part > 0:
            decimal_int = int(round(decimal_part * 100))
            if decimal_int > 0:
                jiao = decimal_int // 10
                fen = decimal_int % 10
                if jiao > 0:
                    result += digits[jiao] + '角'
                if fen > 0:
                    result += digits[fen] + '分'
                elif jiao == 0:
                    result += '整'
            else:
                result += '整'
        else:
            if integer_part > 0:
                result += '整'
        return result

    # ============================================================
    # 确认函生成（接受预计算缓存，避免重复计算）
    # ============================================================

    def create_confirmation_letters(self, supplier_data_cache, processor, output_dir,
                                     hotel_address='', finance_contact='', email_address='',
                                     output_mode='single', employee_department_name='员工餐厅'):
        """
        使用预计算的供应商数据生成确认函。
        supplier_data_cache 结构:
          {supplier_name: {'df': prepared_df, 'summary': {...}, 'category_summary': {...}}}
        """
        letter_files = []

        for supplier_name, data in supplier_data_cache.items():
            prepared_df = data['df']
            base_summary = data['summary']
            base_category_summary = data['category_summary']

            if output_mode == 'by_tax_all' and '税率' in prepared_df.columns:
                tax_rates = prepared_df['税率'].dropna().unique()
                if len(tax_rates) > 1:
                    for tax_rate, tax_df in prepared_df.groupby('税率', dropna=False):
                        tax_summary = processor.calculate_summary(tax_df)
                        tax_details = tax_df.to_dict('records')
                        tax_category_summary = processor.calculate_category_summary(
                            tax_df, employee_department_name)

                        tax_label = (str(int(tax_rate * 100)) + 'Pct'
                                     if pd.notna(tax_rate) and tax_rate != 0 else '0Pct')

                        filepath = self._create_one_letter(
                            supplier_name, tax_label, tax_summary, tax_details, output_dir,
                            hotel_address, finance_contact, email_address,
                            tax_category_summary, output_mode='by_tax_all')
                        letter_files.append(filepath)
                else:
                    tax_label = self._get_tax_label(prepared_df)
                    details = prepared_df.to_dict('records')
                    filepath = self._create_one_letter(
                        supplier_name, tax_label, base_summary, details, output_dir,
                        hotel_address, finance_contact, email_address,
                        base_category_summary, output_mode='by_tax_all')
                    letter_files.append(filepath)
            else:
                details = prepared_df.to_dict('records')
                tax_label = '' if output_mode == 'single' else self._get_tax_label(prepared_df)
                filepath = self._create_one_letter(
                    supplier_name, tax_label, base_summary, details, output_dir,
                    hotel_address, finance_contact, email_address,
                    base_category_summary, output_mode=output_mode)
                letter_files.append(filepath)

        return letter_files

    def _get_tax_label(self, df):
        """从 DataFrame 提取税率标签"""
        if '税率' not in df.columns:
            return '0%'
        tax_rates = df['税率'].dropna().unique()
        if len(tax_rates) == 0:
            return '0%'
        rates = sorted([float(r) for r in tax_rates if float(r) != 0])
        if not rates:
            return '0%'
        return '%，'.join([f'{int(r * 100)}%' for r in rates]) + '%'

    def _create_one_letter(self, supplier_name, tax_label, summary, details, output_dir,
                           hotel_address, finance_contact, email_address,
                           category_summary=None, output_mode='single'):
        wb = Workbook()
        ws_statement = wb.active
        ws_statement.title = 'Statement'
        ws_letter = wb.create_sheet(title='确认函')

        date_str = self.date_range.split(' 至 ')[0].replace('-', '')[:6]
        safe_supplier_name = ''.join(c for c in supplier_name if c.isalnum() or c in (' ', '-', '_')).strip()
        if not safe_supplier_name:
            safe_supplier_name = 'Unknown'

        styles = self._create_header_styles()

        # ---- Statement sheet ----
        ws_statement['A1'] = self.hotel_name
        ws_statement['A1'].font = styles['title_font']
        ws_statement['A1'].alignment = styles['center_align']
        ws_statement.merge_cells('A1:O1')

        display_label = '多税率' if (output_mode == 'single' and not tax_label) else tax_label
        ws_statement['A2'] = f'供货明细表（{display_label}）'
        ws_statement['A2'].font = styles['header_font']
        ws_statement['A2'].alignment = styles['center_align']
        ws_statement.merge_cells('A2:O2')

        ws_statement['A3'] = '供应商名称：'
        ws_statement['A3'].font = styles['label_font']
        ws_statement['B3'] = supplier_name
        ws_statement['B3'].font = styles['label_font']

        ws_statement['C3'] = '小计金额(结算)：'
        ws_statement['C3'].font = styles['label_font']
        ws_statement['D3'] = summary['小计金额(结算)']
        ws_statement['D3'].font = Font(name='Arial', size=11)
        ws_statement['D3'].number_format = '#,##0.00'

        ws_statement['A4'] = '对账周期：'
        ws_statement['A4'].font = styles['label_font']
        ws_statement['B4'] = self.date_range
        ws_statement['B4'].font = styles['label_font']

        ws_statement['C4'] = '税额(结算)：'
        ws_statement['C4'].font = styles['label_font']
        ws_statement['D4'] = summary['税额(结算)']
        ws_statement['D4'].font = Font(name='Arial', size=11)
        ws_statement['D4'].number_format = '#,##0.00'

        ws_statement['C5'] = '小计价税(结算)：'
        ws_statement['C5'].font = styles['label_font']
        ws_statement['D5'] = summary['小计价税(结算)']
        ws_statement['D5'].font = Font(name='Arial', size=11)
        ws_statement['D5'].number_format = '#,##0.00'

        self._apply_sheet_formatting(ws_statement, details, summary)

        ws_statement.page_setup.scale = 53
        ws_statement.print_title_rows = '1:6'
        ws_statement.oddFooter.left.text = '第 &P 页/共 &N 页'
        ws_statement.page_margins.left = 0.25
        ws_statement.page_margins.right = 0.25
        ws_statement.page_margins.top = 0.75
        ws_statement.page_margins.bottom = 0.75

        # ---- 确认函 sheet ----
        self._write_letter_sheet(ws_letter, supplier_name, summary, tax_label,
                                 category_summary, hotel_address, finance_contact,
                                 email_address, output_mode, styles)

        if output_mode == 'single':
            filename = f"{date_str}-{safe_supplier_name}-确认函.xlsx"
        else:
            filename = f"{date_str}-{safe_supplier_name}-{tax_label}-确认函.xlsx"
        filepath = os.path.join(output_dir, filename)
        wb.save(filepath)
        return filepath

    def _write_letter_sheet(self, ws, supplier_name, summary, tax_label,
                            category_summary, hotel_address, finance_contact,
                            email_address, output_mode, styles):
        """填充确认函 sheet 内容"""
        ws['A1'] = '供应商对账确认函'
        ws['A1'].font = Font(name='微软雅黑', size=11, bold=True)
        ws.merge_cells('A1:G1')
        for col in range(1, 8):
            cell = ws.cell(row=1, column=col)
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
        ws.row_dimensions[1].height = 22

        ws['A3'] = '由酒店（酒店全称）：'
        ws['A3'].font = styles['label_font']
        ws['B3'] = self.hotel_name
        ws['B3'].font = styles['label_font']
        ws.merge_cells('B3:D3')

        ws['A4'] = '地址：'
        ws['A4'].font = styles['label_font']
        ws['B4'] = hotel_address
        ws['B4'].font = styles['label_font']
        ws.merge_cells('B4:G4')

        ws['A5'] = '财务部联系人：'
        ws['A5'].font = styles['label_font']
        ws['B5'] = finance_contact
        ws['B5'].font = styles['label_font']
        ws.merge_cells('B5:G5')

        ws['A6'] = '致供应商（供应商全称）：'
        ws['A6'].font = styles['label_font']
        ws['B6'] = supplier_name
        ws['B6'].font = styles['label_font']
        ws.merge_cells('B6:D6')

        ws['A7'] = '税务登记号码：'
        ws['A7'].font = styles['label_font']
        ws.merge_cells('A7:G7')

        ws['A8'] = '对账联系人：'
        ws['A8'].font = styles['label_font']
        ws.merge_cells('A8:G8')

        ws['A10'] = '经酒店与供应商共同核对，确认产生如下交易货款：'
        ws['A10'].font = styles['label_font']
        ws.merge_cells('A10:G10')

        total_with_tax = summary['小计价税(结算)']
        chinese_total = self._chinese_number(total_with_tax)

        ws['A11'] = '➢ 含税总金额人民币大写：'
        ws['A11'].font = styles['label_font']
        ws['B11'] = f'{chinese_total}（小写：{total_with_tax:.2f}元）'
        ws['B11'].font = styles['label_font']
        ws.merge_cells('B11:G11')

        ws['A12'] = '➢ 不含税金额：'
        ws['A12'].font = styles['label_font']
        ws['B12'] = f'小写{summary["小计金额(结算)"]:.2f}元'
        ws['B12'].font = styles['label_font']
        ws.merge_cells('B12:G12')

        ws['A13'] = '➢ 增值税税款：'
        ws['A13'].font = styles['label_font']
        tax_display = '多税率' if (output_mode == 'single' and not tax_label) else tax_label
        ws['B13'] = f'小写{summary["税额(结算)"]:.2f}元 (税率：{tax_display})'
        ws['B13'].font = styles['label_font']
        ws.merge_cells('B13:G13')

        ws['A14'] = '货款所属期间：'
        ws['A14'].font = styles['label_font']
        ws['B14'] = self.date_range
        ws['B14'].font = styles['label_font']
        ws.merge_cells('B14:G14')

        ws['A16'] = '明细对账信息如下：'
        ws['A16'].font = styles['label_font']
        ws.merge_cells('A16:F16')

        # 品类汇总表头
        self._write_category_table(ws, category_summary, styles)

        # 备注区域
        row = 27
        ws[f'A{row}'] = '备注：'
        ws[f'A{row}'].font = styles['label_font']
        ws.merge_cells(f'A{row}:G{row}')

        notes = [
            '3. 本函由双方核对原始收货单据后填写，供应商当月供货数据与本函如有差异，请注明',
            '4. 供应商根据核对后确认的金额开具相关增值税发票给酒店',
            '5. 请供应商在确认后，需加盖公章或财务专用章，扫描后邮件回复给酒店',
            '6. 建议随确认函发送增值税发票号和发票金额以及发票复印件',
            f'7. 电子邮件发送至：{email_address}'
        ]
        for i, note in enumerate(notes):
            r = i + 28
            ws[f'A{r}'] = note
            ws[f'A{r}'].font = styles['label_font']
            ws.merge_cells(f'A{r}:G{r}')

        ws['A36'] = '供应商确认日期：_______年_______月______日'
        ws['A36'].font = styles['label_font']
        ws.merge_cells('A36:D36')

        ws['A37'] = '供应商盖章确认'
        ws['A37'].font = styles['label_font']
        ws.merge_cells('A37:D37')

        for r in range(3, 26):
            ws.row_dimensions[r].height = 22
        for r in range(27, 38):
            ws.row_dimensions[r].height = 22

        for r in range(1, 38):
            for col in range(1, 11):
                cell = ws.cell(row=r, column=col)
                cell.alignment = Alignment(wrap_text=True, vertical='top')

        ws.page_setup.scale = 68
        ws.print_title_rows = '1:6'
        ws.oddFooter.left.text = '第 &P 页/共 &N 页'
        ws.page_margins.left = 0.25
        ws.page_margins.right = 0.25
        ws.page_margins.top = 0.75
        ws.page_margins.bottom = 0.75

    def _write_category_table(self, ws, category_summary, styles):
        """写入品类汇总表"""
        from config_data.category_mapping import CATEGORY_ORDER

        # 表头行
        ws['A17'] = '品类'
        ws['A17'].font = Font(name='微软雅黑', size=11, bold=True)
        ws['A17'].alignment = Alignment(horizontal='center', vertical='center')
        ws['A17'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')

        ws['B17'] = '员餐'
        ws['B17'].font = Font(name='微软雅黑', size=11, bold=True)
        ws['B17'].alignment = Alignment(horizontal='center', vertical='center')
        ws['B17'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
        ws.merge_cells('B17:C17')

        ws['D17'] = '其他餐饮点 - 非员餐'
        ws['D17'].font = Font(name='微软雅黑', size=11, bold=True)
        ws['D17'].alignment = Alignment(horizontal='center', vertical='center')
        ws['D17'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
        ws.merge_cells('D17:E17')

        ws['F17'] = '当月总应付账款金额'
        ws['F17'].font = Font(name='微软雅黑', size=11, bold=True)
        ws['F17'].alignment = Alignment(horizontal='center', vertical='center')
        ws['F17'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')

        sub_headers = {'B18': '不含税金额', 'C18': '税费', 'D18': '不含税金额', 'E18': '税费',
                       'F18': '价税合计'}
        for col, text in sub_headers.items():
            ws[col] = text
            ws[col].font = Font(name='微软雅黑', size=11, bold=True)
            ws[col].alignment = Alignment(horizontal='center', vertical='center')
            ws[col].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')

        ws.row_dimensions[17].height = 22
        ws.row_dimensions[18].height = 22

        totals = {'员餐_不含税金额': 0, '员餐_税额': 0,
                  '非员餐_不含税金额': 0, '非员餐_税额': 0}

        if category_summary:
            for i, cat in enumerate(CATEGORY_ORDER):
                row = i + 19
                data = category_summary.get(cat, {'员餐_不含税金额': 0, '员餐_税额': 0,
                                                  '非员餐_不含税金额': 0, '非员餐_税额': 0})

                ws[f'A{row}'] = cat
                ws[f'A{row}'].font = Font(name='微软雅黑', size=13)
                ws[f'A{row}'].alignment = Alignment(horizontal='center', vertical='center')

                y_bh = data.get('员餐_不含税金额', 0)
                y_se = data.get('员餐_税额', 0)
                f_bh = data.get('非员餐_不含税金额', 0)
                f_se = data.get('非员餐_税额', 0)
                hj_sj = y_bh + f_bh + y_se + f_se

                ws[f'B{row}'] = round(y_bh, 2) if y_bh != 0 else '-'
                ws[f'C{row}'] = round(y_se, 2) if y_se != 0 else '-'
                ws[f'D{row}'] = round(f_bh, 2) if f_bh != 0 else '-'
                ws[f'E{row}'] = round(f_se, 2) if f_se != 0 else '-'
                ws[f'F{row}'] = round(hj_sj, 2) if hj_sj != 0 else '-'

                for col in range(1, 7):
                    cell = ws.cell(row=row, column=col)
                    if isinstance(cell.value, (int, float)):
                        cell.number_format = '#,##0.00'
                    cell.font = Font(name='微软雅黑', size=11)
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                    cell.border = Border(left=Side(style='thin'), right=Side(style='thin'),
                                         top=Side(style='thin'), bottom=Side(style='thin'))
                ws.row_dimensions[row].height = 22

                totals['员餐_不含税金额'] += y_bh
                totals['员餐_税额'] += y_se
                totals['非员餐_不含税金额'] += f_bh
                totals['非员餐_税额'] += f_se

        # 合计行
        row = 25
        ws[f'A{row}'] = '合计'
        ws[f'A{row}'].font = Font(name='微软雅黑', size=11, bold=True)
        ws[f'A{row}'].alignment = Alignment(horizontal='center', vertical='center')
        ws[f'A{row}'].fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')

        total_bh = totals['员餐_不含税金额'] + totals['非员餐_不含税金额']
        total_se = totals['员餐_税额'] + totals['非员餐_税额']
        total_hj = total_bh + total_se

        ws[f'B{row}'] = round(totals['员餐_不含税金额'], 2) if totals['员餐_不含税金额'] != 0 else '-'
        ws[f'C{row}'] = round(totals['员餐_税额'], 2) if totals['员餐_税额'] != 0 else '-'
        ws[f'D{row}'] = round(totals['非员餐_不含税金额'], 2) if totals['非员餐_不含税金额'] != 0 else '-'
        ws[f'E{row}'] = round(totals['非员餐_税额'], 2) if totals['非员餐_税额'] != 0 else '-'
        ws[f'F{row}'] = round(total_hj, 2) if total_hj != 0 else '-'

        for col in range(1, 7):
            cell = ws.cell(row=row, column=col)
            if isinstance(cell.value, (int, float)):
                cell.number_format = '#,##0.00'
            cell.font = Font(name='微软雅黑', size=11, bold=True)
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = Border(left=Side(style='thin'), right=Side(style='thin'),
                                 top=Side(style='thin'), bottom=Side(style='thin'))
            cell.fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
        ws.row_dimensions[row].height = 22

        # 边框
        for r in range(17, 26):
            for col in range(1, 7):
                cell = ws.cell(row=r, column=col)
                cell.border = Border(left=Side(style='thin'), right=Side(style='thin'),
                                     top=Side(style='thin'), bottom=Side(style='thin'))

        ws.column_dimensions['A'].width = 28
        for col in ['B', 'C', 'D', 'E', 'F']:
            ws.column_dimensions[col].width = 17


