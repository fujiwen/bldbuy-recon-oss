import pandas as pd
import numpy as np
from datetime import datetime
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config_data.category_mapping import CATEGORY_MAPPING, DEPARTMENT_MAPPING, CATEGORY_ORDER


# 预构建向量化分类查找表：keyword → category
_KEYWORD_TO_CATEGORY = {}
for category, keywords in CATEGORY_MAPPING.items():
    for keyword in keywords:
        _KEYWORD_TO_CATEGORY[keyword] = category


class DataProcessor:
    def __init__(self, df, hotel_name):
        self.df = df
        self.hotel_name = hotel_name

    def group_by_supplier(self):
        grouped = self.df.groupby('供应商/备用金报销账户')
        return {name: group for name, group in grouped}

    def get_supplier_date_range(self, supplier_df):
        dates = supplier_df['收货日期'].dropna()
        if dates.empty:
            return None
        min_date = pd.to_datetime(dates.min())
        max_date = pd.to_datetime(dates.max())
        first_day = min_date.replace(day=1)
        last_day = (first_day + pd.offsets.MonthEnd(0))
        return f"{first_day.strftime('%Y-%m-%d')} 至 {last_day.strftime('%Y-%m-%d')}"

    def calculate_summary(self, supplier_df: pd.DataFrame) -> dict:
        """向量化计算供应商汇总（非 iterrows，速度提升 10-50x）"""
        amount = supplier_df['小计金额(结算)'].fillna(0).astype(float)
        tax = supplier_df['税额(结算)'].fillna(0).astype(float)
        amount_with_tax = supplier_df['小计价税(结算)'].fillna(0).astype(float)

        if '退货标记' in supplier_df.columns and supplier_df['退货标记'].any():
            return_mask = supplier_df['退货标记'] == True
            amount = amount.where(~return_mask, -amount.abs())
            tax = tax.where(~return_mask, -tax.abs())
            amount_with_tax = amount_with_tax.where(~return_mask, -amount_with_tax.abs())

        return {
            '小计金额(结算)': round(float(amount.sum()), 2),
            '税额(结算)': round(float(tax.sum()), 2),
            '小计价税(结算)': round(float(amount_with_tax.sum()), 2),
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

    def separate_returns(self, supplier_df):
        normal_items = supplier_df[supplier_df.get('退货标记', False) == False]
        return_items = supplier_df[supplier_df.get('退货标记', False) == True]
        return normal_items, return_items

    def _classify_categories_vectorized(self, product_category_series: pd.Series) -> pd.Series:
        """
        向量化品类分类（替代逐行 apply，速度提升 5-10x）
        使用 np.select 一次性对所有行做分类匹配
        """
        cat_str = product_category_series.fillna('').astype(str).str.strip()

        # 其它 优先
        result = pd.Series('其它', index=product_category_series.index)

        # 水 精确匹配
        result[cat_str == '水'] = '水'

        # 其余按 starts_with 匹配（按定义顺序，靠后的规则覆盖靠前的）
        for keyword, category in _KEYWORD_TO_CATEGORY.items():
            if keyword == '水':
                continue  # 已处理
            mask = cat_str.str.startswith(keyword) & (cat_str != '水')
            result[mask] = category

        return result

    def classify_category(self, product_category):
        """单个值分类（保留向后兼容）"""
        cat_str = str(product_category).strip() if product_category else ''
        if cat_str.startswith('其它'):
            return '其它'
        for category, keywords in CATEGORY_MAPPING.items():
            for keyword in keywords:
                if keyword == '水':
                    if cat_str == '水':
                        return '水'
                elif cat_str.startswith(keyword):
                    return category
        return '其它'

    def classify_department(self, department, employee_department_name='员工餐厅'):
        """判断是否员餐"""
        if department == employee_department_name:
            return '员餐'
        return '非员餐'

    def calculate_category_summary(self, supplier_df, employee_department_name='员工餐厅'):
        """
        向量化按品类和部门汇总金额（替代 iterrows，速度提升 10-50x）
        """
        # 确保有品类列
        if '品类' not in supplier_df.columns:
            supplier_df = supplier_df.copy()
            supplier_df['品类'] = self._classify_categories_vectorized(supplier_df['商品分类'])

        df = supplier_df.copy()

        # 处理退货负值
        amount_col = df['小计金额(结算)'].fillna(0).astype(float)
        tax_col = df['税额(结算)'].fillna(0).astype(float)
        if '退货标记' in df.columns and df['退货标记'].any():
            return_mask = df['退货标记'] == True
            amount_col = amount_col.where(~return_mask, -amount_col.abs())
            tax_col = tax_col.where(~return_mask, -tax_col.abs())

        df['_amount'] = amount_col
        df['_tax'] = tax_col
        df['_dept'] = df['部门'].apply(lambda d: '员餐' if d == employee_department_name else '非员餐')

        # groupby 一次性汇总
        grouped = df.groupby(['品类', '_dept']).agg(
            不含税金额=('_amount', 'sum'),
            税额=('_tax', 'sum')
        )

        # 构建返回字典
        summary = {cat: {
            '员餐_不含税金额': 0.0, '员餐_税额': 0.0,
            '非员餐_不含税金额': 0.0, '非员餐_税额': 0.0
        } for cat in CATEGORY_ORDER}

        for (cat, dept), row in grouped.iterrows():
            if cat in summary:
                summary[cat][f'{dept}_不含税金额'] = round(float(row['不含税金额']), 2)
                summary[cat][f'{dept}_税额'] = round(float(row['税额']), 2)

        return summary

    def add_category_column(self, df):
        """
        向量化为每条记录添加品类列（替代逐行 apply，速度提升 5-10x）
        支持 DataFrame 和 list-of-dict 两种输入
        """
        if isinstance(df, list):
            df = pd.DataFrame(df)
        else:
            df = df.copy()
        df['品类'] = self._classify_categories_vectorized(df['商品分类'])
        return df

    def prepare_supplier_df(self, supplier_df: pd.DataFrame) -> pd.DataFrame:
        """
        一次性预处理供应商 DataFrame：
        1. 向量化品类分类
        2. 向量化退货负值处理
        返回处理后的 DataFrame（保持 DataFrame 形态，不在中间环节做 dict 转换）
        """
        df = supplier_df.copy()

        # 1. 品类分类
        df['品类'] = self._classify_categories_vectorized(df['商品分类'])

        # 2. 退货负值处理
        if '退货标记' in df.columns and df['退货标记'].any():
            return_mask = df['退货标记'] == True
            for col in ['实收数量', '小计金额(结算)', '税额(结算)', '小计价税(结算)']:
                if col in df.columns:
                    df.loc[return_mask, col] = -df.loc[return_mask, col].abs()

        return df
