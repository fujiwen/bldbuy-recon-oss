import pandas as pd
from datetime import datetime

# 预定义 dtype 映射，加速 read_excel 解析（减少类型推断开销）
_DTYPE_MAP = {
    '收货日期': 'str',
    '收货单号': 'str',
    '商品名称': 'str',
    '实收数量': 'float64',
    '基本单位': 'str',
    '单价(结算)': 'float64',
    '小计金额(结算)': 'float64',
    '税额(结算)': 'float64',
    '小计价税(结算)': 'float64',
    '部门': 'str',
    '税率': 'float64',
    '供应商/备用金报销账户': 'str',
    '商品分类': 'str',
    '订单号': 'str',
    '退货合计金额(结算)': 'float64',
    '退货合计税额(结算)': 'float64',
    '退货合计价税(结算)': 'float64',
    '合计退货数量': 'float64',
}


class ExcelParser:
    def __init__(self, file_path, data_start_row=None, return_file_path=None):
        self.file_path = file_path
        self.return_file_path = return_file_path
        self.key_columns = ['收货日期', '供应商/备用金报销账户', '商品分类']

        if data_start_row is not None:
            self.data_start_row = data_start_row
        else:
            self.data_start_row = self._auto_detect_header_row(file_path)

    @staticmethod
    def detect_header_row(file_path, key_columns=None):
        """
        静态方法：扫描第 49-69 行检测标题行。
        外部（如 validate_file_columns）可调用此方法，避免重复读取。
        返回 (header_row, found) 的元组
        """
        if key_columns is None:
            key_columns = ['收货日期', '供应商/备用金报销账户', '商品分类']

        # 一次性读取前 70 行到内存，在内存中检测标题行
        try:
            # 尝试用 header=None 读取前 70 行
            df_preview = pd.read_excel(file_path, header=None, nrows=70)
        except Exception:
            return 49, False

        for row_idx in range(49, min(69, len(df_preview))):
            # 将该行作为列名检查
            candidate_headers = df_preview.iloc[row_idx].dropna().astype(str).tolist()
            if all(col in candidate_headers for col in key_columns):
                return row_idx, True

        return 49, False

    def _auto_detect_header_row(self, file_path):
        """自动检测标题行（保留实例方法以兼容旧代码）"""
        header_row, _ = self.detect_header_row(file_path, self.key_columns)
        return header_row

    def _read_excel_with_dtype(self, file_path, **kwargs):
        """
        带 dtype 的 read_excel 封装，自动过滤不存在的列
        """
        df = pd.read_excel(file_path, **kwargs)
        # 只保留实际存在的列的 dtype
        existing_dtypes = {k: v for k, v in _DTYPE_MAP.items() if k in df.columns}
        if existing_dtypes:
            try:
                df = df.astype(existing_dtypes)
            except (ValueError, KeyError):
                pass  # 类型转换失败时保持原样
        return df

    def parse_receipt(self):
        df = self._read_excel_with_dtype(self.file_path, header=self.data_start_row)

        required_columns = [
            '收货日期', '收货单号', '商品名称', '实收数量', '基本单位',
            '单价(结算)', '小计金额(结算)', '税额(结算)', '小计价税(结算)',
            '部门', '税率', '供应商/备用金报销账户', '商品分类'
        ]

        optional_return_columns = [
            '退货合计金额(结算)', '退货合计税额(结算)', '退货合计价税(结算)', '合计退货数量'
        ]

        optional_extra_columns = ['订单号']

        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            raise ValueError(f"缺少必要的列: {', '.join(missing)}")

        all_columns = required_columns \
            + [col for col in optional_return_columns if col in df.columns] \
            + [col for col in optional_extra_columns if col in df.columns]

        return df[all_columns]

    def parse_return_data(self):
        if not self.return_file_path or not pd.io.common.file_exists(self.return_file_path):
            return pd.DataFrame()

        df = self._read_excel_with_dtype(self.return_file_path, header=51)

        column_mapping = {
            '退货合计金额(结算)': '小计金额(结算)',
            '退货合计税额(结算)': '税额(结算)',
            '退货合计价税(结算)': '小计价税(结算)',
            '合计退货数量': '实收数量'
        }

        required_columns = [
            '收货日期', '收货单号', '商品名称', '实收数量', '基本单位',
            '单价(结算)', '退货合计金额(结算)', '退货合计税额(结算)', '退货合计价税(结算)',
            '部门', '税率', '供应商/备用金报销账户', '商品分类', '合计退货数量'
        ]

        optional_columns = ['订单号']

        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            return pd.DataFrame()

        all_columns = required_columns + [col for col in optional_columns if col in df.columns]
        df = df[all_columns].copy()

        for return_col, normal_col in column_mapping.items():
            if return_col in df.columns:
                df[normal_col] = df[return_col]

        df = df.drop(columns=[col for col in column_mapping.keys() if col in df.columns])

        df['退货标记'] = True

        return df

    def parse_all_with_returns(self):
        receipt_df = self.parse_receipt()
        receipt_df['退货标记'] = False

        return_df = self.parse_return_data()

        if not return_df.empty:
            combined_df = pd.concat([receipt_df, return_df], ignore_index=True)
        else:
            combined_df = receipt_df

        return combined_df

    def parse_receipt_only(self):
        df = self.parse_receipt()
        df['退货标记'] = False

        return_columns = ['退货合计金额(结算)', '退货合计税额(结算)', '退货合计价税(结算)']
        has_return_columns = all(col in df.columns for col in return_columns)

        if has_return_columns:
            has_return_data = (df['退货合计金额(结算)'].notna().any()
                               | df['退货合计税额(结算)'].notna().any()
                               | df['退货合计价税(结算)'].notna().any())
            if has_return_data:
                return_mask = (df['退货合计金额(结算)'].notna()
                               | df['退货合计税额(结算)'].notna()
                               | df['退货合计价税(结算)'].notna())

                return_df = df[return_mask].copy()
                return_df['退货标记'] = True
                return_df['实收数量'] = -return_df['合计退货数量'].abs()
                return_df['小计金额(结算)'] = -return_df['退货合计金额(结算)'].abs()
                return_df['税额(结算)'] = -return_df['退货合计税额(结算)'].abs()
                return_df['小计价税(结算)'] = -return_df['退货合计价税(结算)'].abs()

                df = pd.concat([df, return_df], ignore_index=True)

        return df

    def get_date_range(self, combined_df=None):
        if combined_df is not None:
            df = combined_df
        else:
            df = self._read_excel_with_dtype(self.file_path, header=self.data_start_row)
        if '收货日期' not in df.columns:
            raise ValueError("缺少收货日期列")

        dates = df['收货日期'].dropna()
        if dates.empty:
            raise ValueError("收货日期数据为空")

        min_date = pd.to_datetime(dates.min())
        max_date = pd.to_datetime(dates.max())

        first_day = min_date.replace(day=1)
        last_day = max_date

        if first_day.month == last_day.month:
            last_day = last_day.replace(day=1)
            last_day = (last_day + pd.offsets.MonthEnd(0))
        else:
            last_day = last_day.replace(day=1)
            last_day = (last_day + pd.offsets.MonthEnd(0))

        first_str = first_day.strftime('%Y-%m-%d')
        last_str = last_day.strftime('%Y-%m-%d')

        return f"{first_str} 至 {last_str}"

    def get_suppliers(self, combined_df=None):
        if combined_df is not None:
            df = combined_df
        else:
            df = self._read_excel_with_dtype(self.file_path, header=self.data_start_row)
        if '供应商/备用金报销账户' not in df.columns:
            raise ValueError("缺少供应商列")

        return df['供应商/备用金报销账户'].unique().tolist()
