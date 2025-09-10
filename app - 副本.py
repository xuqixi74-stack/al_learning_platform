# -*- coding: utf-8 -*-
"""
AI学习辅助网站平台
=================

一个基于Flask的AI算法学习平台，提供多种机器学习算法的可视化展示、
代码模板和文件上传功能。

作者: 徐齐熹
版本: 1.0
创建日期: 2025年8月
"""

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, abort
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
from werkzeug.utils import secure_filename

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS and \
           is_safe_filename(secure_filename(filename))

import json
from datetime import datetime, timedelta
import glob
import re
import sqlite3

# ================================
# 应用初始化和配置
# ================================

# 创建Flask应用实例
app = Flask(__name__)

# 设置应用密钥（用于会话管理和消息闪烁）
# 注意：在生产环境中请使用更安全的密钥
app.secret_key = 'your-secret-key-change-this-in-production'

# 初始化LoginManager
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# 数据库初始化
def init_db():
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1,
            banned_until DATETIME DEFAULT NULL
        )
    ''')
    # 添加默认管理员账户（如果不存在）
    cursor.execute("SELECT * FROM users WHERE username = 'admin'")
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ('admin', generate_password_hash('admin123'), 'admin')
        )
    conn.commit()
    conn.close()

init_db()

class User(UserMixin):
    def __init__(self, id, username, role):
        self.id = id
        self.username = username
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user_data = cursor.fetchone()
    conn.close()
    if user_data:
        return User(user_data[0], user_data[1], user_data[3])
    return None

# ================================
# 文件上传配置
# ================================

# 上传文件存储路径
UPLOAD_FOLDER = 'static/uploads'

# 允许上传的文件扩展名
ALLOWED_EXTENSIONS = {
    'py',      # Python源代码文件
    'ipynb',   # Jupyter Notebook文件
    'txt',     # 文本文件
    'pdf',     # PDF文档
    'png',     # PNG图片
    'jpg',     # JPEG图片
    'jpeg',    # JPEG图片
    'csv',     # CSV数据文件
    'json'     # JSON数据文件
}

# 设置上传文件夹配置
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# 设置最大文件大小（16MB）
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# 确保上传目录存在
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
CUSTOM_ALGO_PATH = 'custom_algorithms.json'
UPDATE_LOG_PATH = 'update_log.json'


# ================================
# 用户认证路由
# ================================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if not username or not password:
            return jsonify({'status': 'fail', 'msg': '用户名或密码不能为空'})
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user_data = cursor.fetchone()
        if not user_data:
            # 自动注册
            cursor.execute(
                "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                (username, generate_password_hash(password), 'user')
            )
            conn.commit()
            cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
            user_data = cursor.fetchone()
        conn.close()
        if not check_password_hash(user_data[2], password):
            return jsonify({'status': 'fail', 'msg': '密码错误'})
        if not user_data[4]:
            return jsonify({'status': 'fail', 'msg': '账号已被禁用'})
        login_user(User(user_data[0], user_data[1], user_data[3]))
        return jsonify({'status': 'ok'})
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/admin')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        abort(403)
    
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users")
    users = cursor.fetchall()
    conn.close()
    
    return render_template('admin.html', users=users)

@app.route('/ban_user', methods=['POST'])
@login_required
def ban_user():
    if current_user.role != 'admin':
        abort(403)
    
    user_id = request.form['user_id']
    duration = request.form['duration']
    
    if duration == '1h':
        banned_until = datetime.now() + timedelta(hours=1)
    elif duration == '2d':
        banned_until = datetime.now() + timedelta(days=2)
    elif duration == '7d':
        banned_until = datetime.now() + timedelta(days=7)
    elif duration == '1m':
        banned_until = datetime.now() + timedelta(days=30)
    elif duration == 'forever':
        banned_until = None
    
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET is_active = ?, banned_until = ? WHERE id = ?",
        (False, banned_until.strftime('%Y-%m-%d %H:%M:%S') if banned_until else None, user_id)
    )
    conn.commit()
    conn.close()
    
    flash('用户已禁用', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/unban_user', methods=['POST'])
@login_required
def unban_user():
    if current_user.role != 'admin':
        abort(403)
    
    user_id = request.form['user_id']
    
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET is_active = ?, banned_until = NULL WHERE id = ?",
        (True, user_id)
    )
    conn.commit()
    conn.close()
    
    flash('用户已解禁', 'success')
    return redirect(url_for('admin_dashboard'))

# ================================
# 工具函数
# ================================

def allowed_file(filename):
    """
    检查文件扩展名是否被允许
    
    参数:
        filename (str): 文件名
    
    返回:
        bool: 如果文件扩展名被允许则返回True，否则返回False
    """
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def create_algorithm_folder(algorithm_id):
    """
    为特定算法创建专用文件夹
    
    参数:
        algorithm_id (str): 算法标识符
    
    返回:
        str: 创建的文件夹路径
    """
    algorithm_folder = os.path.join(app.config['UPLOAD_FOLDER'], algorithm_id)
    os.makedirs(algorithm_folder, exist_ok=True)
    return algorithm_folder


def log_upload_activity(algorithm_id, filename, file_size=None):
    """
    记录文件上传活动（可扩展为数据库记录）
    
    参数:
        algorithm_id (str): 算法标识符
        filename (str): 上传的文件名
        file_size (int): 文件大小（字节）
    """
    log_entry = {
        'timestamp': datetime.now().isoformat(),
        'algorithm_id': algorithm_id,
        'filename': filename,
        'file_size': file_size
    }
    print(f"[上传日志] {log_entry}")  # 简单日志，可替换为更复杂的日志系统

# ================================
# AI算法数据配置
# ================================

AI_ALGORITHMS = {
    # 线性回归算法配置
    'linear_regression': {
        'title': '线性回归 (Linear Regression)',
        'description': '用于预测连续数值的监督学习算法，通过拟合最佳直线来建立特征与目标值之间的线性关系',
        'diagram': 'linear_regression_diagram.png',
        'logic_flow': 'linear_regression_logic_flow.jpg',
        'category': 'supervised_learning',
        'difficulty': 'beginner',
        'template_code': '''# ==========================================
# 线性回归算法完整示例
# ==========================================

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, r2_score, mean_absolute_error
import matplotlib.pyplot as plt
import seaborn as sns

# 设置中文字体和图形样式
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False
sns.set_style("whitegrid")

print("=" * 50)
print("线性回归算法演示")
print("=" * 50)

# ==========================================
# 1. 数据准备
# ==========================================

# 生成示例数据：房屋面积与价格的关系
np.random.seed(42)  # 设置随机种子以确保结果可重现
n_samples = 200

# 特征：房屋面积 (平方米)
X = np.random.rand(n_samples, 1) * 200 + 50  # 50-250平方米

# 目标值：房屋价格 = 面积 * 价格系数 + 基础价格 + 噪声
price_per_sqm = 8000  # 每平方米8000元
base_price = 100000   # 基础价格10万元
noise = np.random.randn(n_samples) * 50000  # 添加噪声

y = price_per_sqm * X.squeeze() + base_price + noise

# 创建特征名称
feature_names = ['房屋面积(平方米)']

print(f"数据集大小: {n_samples} 个样本")
print(f"特征维度: {X.shape[1]} 维")
print(f"价格范围: {y.min():.0f} - {y.max():.0f} 元")

# ==========================================
# 2. 数据分割
# ==========================================

# 将数据分割为训练集和测试集（8:2比例）
X_train, X_test, y_train, y_test = train_test_split(
    X, y, 
    test_size=0.2,      # 20%作为测试集
    random_state=42     # 随机种子
)

print(f"\\n训练集大小: {X_train.shape[0]} 个样本")
print(f"测试集大小: {X_test.shape[0]} 个样本")

# ==========================================
# 3. 模型训练
# ==========================================

# 创建线性回归模型
model = LinearRegression()

# 训练模型
print("\\n正在训练模型...")
model.fit(X_train, y_train)

# 获取模型参数
slope = model.coef_[0]          # 斜率（回归系数）
intercept = model.intercept_    # 截距

print(f"模型训练完成！")
print(f"回归方程: y = {slope:.2f} * x + {intercept:.2f}")
print(f"回归系数 (斜率): {slope:.2f}")
print(f"截距: {intercept:.2f}")

# ==========================================
# 4. 模型预测
# ==========================================

# 对训练集和测试集进行预测
y_train_pred = model.predict(X_train)
y_test_pred = model.predict(X_test)

print("\\n模型预测完成！")

# ==========================================
# 5. 模型评估
# ==========================================

# 计算评估指标
train_r2 = r2_score(y_train, y_train_pred)
test_r2 = r2_score(y_test, y_test_pred)

train_mse = mean_squared_error(y_train, y_train_pred)
test_mse = mean_squared_error(y_test, y_test_pred)

train_mae = mean_absolute_error(y_train, y_train_pred)
test_mae = mean_absolute_error(y_test, y_test_pred)

print("\\n" + "=" * 30)
print("模型评估结果")
print("=" * 30)
print(f"训练集 R² 得分: {train_r2:.4f}")
print(f"测试集 R² 得分: {test_r2:.4f}")
print(f"训练集 均方误差 (MSE): {train_mse:.0f}")
print(f"测试集 均方误差 (MSE): {test_mse:.0f}")
print(f"训练集 平均绝对误差 (MAE): {train_mae:.0f}")
print(f"测试集 平均绝对误差 (MAE): {test_mae:.0f}")

# 判断模型性能
if test_r2 > 0.8:
    print("\\n模型性能: 优秀 ✅")
elif test_r2 > 0.6:
    print("\\n模型性能: 良好 ✅")
elif test_r2 > 0.4:
    print("\\n模型性能: 一般 ⚠️")
else:
    print("\\n模型性能: 需要改进 ❌")

# ==========================================
# 6. 结果可视化
# ==========================================

# 创建图形
fig, axes = plt.subplots(2, 2, figsize=(15, 12))
fig.suptitle('线性回归分析结果', fontsize=16, fontweight='bold')

# 子图1: 散点图和回归线
axes[0, 0].scatter(X_train, y_train, alpha=0.6, color='blue', label='训练数据', s=30)
axes[0, 0].scatter(X_test, y_test, alpha=0.6, color='red', label='测试数据', s=30)

# 绘制回归线
X_line = np.linspace(X.min(), X.max(), 100).reshape(-1, 1)
y_line = model.predict(X_line)
axes[0, 0].plot(X_line, y_line, color='green', linewidth=2, label='回归线')

axes[0, 0].set_xlabel('房屋面积 (平方米)')
axes[0, 0].set_ylabel('房屋价格 (元)')
axes[0, 0].set_title('线性回归拟合结果')
axes[0, 0].legend()
axes[0, 0].grid(True, alpha=0.3)

# 子图2: 预测值 vs 真实值
axes[0, 1].scatter(y_test, y_test_pred, alpha=0.6, color='purple', s=40)
axes[0, 1].plot([y.min(), y.max()], [y.min(), y.max()], 'r--', linewidth=2, label='完美预测线')
axes[0, 1].set_xlabel('真实价格 (元)')
axes[0, 1].set_ylabel('预测价格 (元)')
axes[0, 1].set_title(f'预测效果 (R² = {test_r2:.4f})')
axes[0, 1].legend()
axes[0, 1].grid(True, alpha=0.3)

# 子图3: 残差图
residuals = y_test - y_test_pred
axes[1, 0].scatter(y_test_pred, residuals, alpha=0.6, color='orange', s=40)
axes[1, 0].axhline(y=0, color='red', linestyle='--', linewidth=2)
axes[1, 0].set_xlabel('预测价格 (元)')
axes[1, 0].set_ylabel('残差 (元)')
axes[1, 0].set_title('残差分析')
axes[1, 0].grid(True, alpha=0.3)

# 子图4: 评估指标柱状图
metrics = ['R²', 'MSE (万)', 'MAE (万)']
train_values = [train_r2, train_mse/10000, train_mae/10000]
test_values = [test_r2, test_mse/10000, test_mae/10000]

x_pos = np.arange(len(metrics))
width = 0.35

axes[1, 1].bar(x_pos - width/2, train_values, width, label='训练集', color='skyblue')
axes[1, 1].bar(x_pos + width/2, test_values, width, label='测试集', color='lightcoral')
axes[1, 1].set_xlabel('评估指标')
axes[1, 1].set_ylabel('指标值')
axes[1, 1].set_title('模型评估指标对比')
axes[1, 1].set_xticks(x_pos)
axes[1, 1].set_xticklabels(metrics)
axes[1, 1].legend()
axes[1, 1].grid(True, alpha=0.3, axis='y')

# 调整子图间距
plt.tight_layout()

# 显示图形
plt.show()

# ==========================================
# 7. 模型应用示例
# ==========================================

print("\\n" + "=" * 30)
print("模型应用示例")
print("=" * 30)

# 预测不同面积房屋的价格
test_areas = [80, 120, 160, 200]
print("房屋面积预测:")
for area in test_areas:
    predicted_price = model.predict([[area]])[0]
    print(f"面积 {area} 平方米 -> 预测价格: ¥{predicted_price:,.0f}")

print("\\n程序运行完毕！")'''
    },

    # 决策树算法配置
    'decision_tree': {
        'title': '决策树 (Decision Tree)',
        'description': '基于树形结构进行决策的分类/回归算法，通过一系列判断条件将数据逐步分类',
        'diagram': 'decision_tree_diagram.png',
        'logic_flow': 'decision_tree_flow.png',
        'category': 'supervised_learning',
        'difficulty': 'beginner',
        'template_code': '''# ==========================================
# 决策树算法完整示例
# ==========================================

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier
from sklearn.datasets import make_classification
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.tree import plot_tree

# 设置中文字体和图形样式
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False
sns.set_style("whitegrid")

print("=" * 50)
print("决策树分类算法演示")
print("=" * 50)

# ==========================================
# 1. 数据准备
# ==========================================

# 生成示例数据：客户信贷审批数据
np.random.seed(42)

# 使用make_classification生成分类数据
X, y = make_classification(
    n_samples=1000,          # 样本数量
    n_features=6,            # 特征数量
    n_informative=4,         # 有用特征数量
    n_redundant=2,           # 冗余特征数量
    n_classes=2,             # 类别数量
    n_clusters_per_class=1,  # 每个类别的簇数量
    random_state=42
)

# 创建特征名称（模拟银行贷款审批特征）
feature_names = [
    '年收入(万元)', 
    '工作年限(年)', 
    '信用评分', 
    '负债比率(%)', 
    '资产价值(万元)', 
    '教育程度'
]

# 类别名称
class_names = ['拒绝贷款', '批准贷款']

# 转换为DataFrame以便更好地处理
df = pd.DataFrame(X, columns=feature_names)
df['贷款结果'] = y

print(f"数据集大小: {X.shape[0]} 个样本")
print(f"特征数量: {X.shape[1]} 个")
print(f"类别分布:")
print(f"  - 拒绝贷款: {np.sum(y == 0)} 个样本 ({np.sum(y == 0)/len(y)*100:.1f}%)")
print(f"  - 批准贷款: {np.sum(y == 1)} 个样本 ({np.sum(y == 1)/len(y)*100:.1f}%)")

# 显示数据概览
print("\\n数据概览:")
print(df.describe().round(2))

# ==========================================
# 2. 数据分割
# ==========================================

# 将数据分割为训练集和测试集（8:2比例）
X_train, X_test, y_train, y_test = train_test_split(
    X, y, 
    test_size=0.2,          # 20%作为测试集
    random_state=42,        # 随机种子
    stratify=y              # 保持类别比例
)

print(f"\\n数据分割结果:")
print(f"训练集大小: {X_train.shape[0]} 个样本")
print(f"测试集大小: {X_test.shape[0]} 个样本")

# ==========================================
# 3. 模型训练
# ==========================================

# 创建决策树分类器
model = DecisionTreeClassifier(
    max_depth=6,            # 最大深度，防止过拟合
    min_samples_split=20,   # 内部节点最小样本数
    min_samples_leaf=10,    # 叶子节点最小样本数
    random_state=42,        # 随机种子
    criterion='gini'        # 分裂标准：基尼不纯度
)

# 训练模型
print("\\n正在训练决策树模型...")
model.fit(X_train, y_train)
print("模型训练完成！")

# 获取决策树信息
print(f"\\n决策树信息:")
print(f"树的深度: {model.get_depth()}")
print(f"叶子节点数量: {model.get_n_leaves()}")

# ==========================================
# 4. 模型预测
# ==========================================

# 对训练集和测试集进行预测
y_train_pred = model.predict(X_train)
y_test_pred = model.predict(X_test)

# 获取预测概率
y_test_proba = model.predict_proba(X_test)

print("\\n模型预测完成！")

# ==========================================
# 5. 模型评估
# ==========================================

# 计算准确率
train_accuracy = accuracy_score(y_train, y_train_pred)
test_accuracy = accuracy_score(y_test, y_test_pred)

print("\\n" + "=" * 40)
print("模型评估结果")
print("=" * 40)
print(f"训练集准确率: {train_accuracy:.4f} ({train_accuracy*100:.2f}%)")
print(f"测试集准确率: {test_accuracy:.4f} ({test_accuracy*100:.2f}%)")

# 详细分类报告
print("\\n详细分类报告 (测试集):")
print(classification_report(y_test, y_test_pred, 
                          target_names=class_names, 
                          digits=4))

# 特征重要性
feature_importance = model.feature_importances_
print("\\n特征重要性排序:")
importance_df = pd.DataFrame({
    '特征名称': feature_names,
    '重要性': feature_importance
}).sort_values('重要性', ascending=False)

for idx, row in importance_df.iterrows():
    print(f"  {row['特征名称']}: {row['重要性']:.4f}")

# ==========================================
# 6. 结果可视化
# ==========================================

# 创建图形
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle('决策树分类分析结果', fontsize=16, fontweight='bold')

# 子图1: 决策树可视化 (简化版)
plot_tree(model, 
          max_depth=3,  # 只显示前3层
          feature_names=feature_names,
          class_names=class_names,
          filled=True,
          rounded=True,
          fontsize=8,
          ax=axes[0, 0])
axes[0, 0].set_title('决策树结构 (前3层)')

# 子图2: 混淆矩阵
cm = confusion_matrix(y_test, y_test_pred)
sns.heatmap(cm, 
            annot=True, 
            fmt='d', 
            cmap='Blues',
            xticklabels=class_names,
            yticklabels=class_names,
            ax=axes[0, 1])
axes[0, 1].set_title('混淆矩阵')
axes[0, 1].set_xlabel('预测标签')
axes[0, 1].set_ylabel('真实标签')

# 子图3: 特征重要性
importance_df.plot(x='特征名称', y='重要性', kind='bar', ax=axes[1, 0], color='skyblue')
axes[1, 0].set_title('特征重要性')
axes[1, 0].set_xlabel('特征')
axes[1, 0].set_ylabel('重要性得分')
axes[1, 0].tick_params(axis='x', rotation=45)
axes[1, 0].grid(True, alpha=0.3, axis='y')

# 子图4: 预测概率分布
axes[1, 1].hist(y_test_proba[:, 1], bins=20, alpha=0.7, color='green', edgecolor='black')
axes[1, 1].axvline(x=0.5, color='red', linestyle='--', linewidth=2, label='决策边界')
axes[1, 1].set_title('批准贷款概率分布')
axes[1, 1].set_xlabel('批准概率')
axes[1, 1].set_ylabel('样本数量')
axes[1, 1].legend()
axes[1, 1].grid(True, alpha=0.3)

# 调整子图间距
plt.tight_layout()

# 显示图形
plt.show()

# ==========================================
# 7. 决策路径分析
# ==========================================

print("\\n" + "=" * 40)
print("决策路径分析示例")
print("=" * 40)

# 选择几个测试样本进行决策路径分析
sample_indices = [0, 1, 2]
decision_path = model.decision_path(X_test[sample_indices])

print("样本决策路径分析:")
for i, sample_idx in enumerate(sample_indices):
    print(f"\\n样本 {sample_idx + 1}:")
    print(f"  特征值: {[f'{feature_names[j]}: {X_test[sample_idx, j]:.2f}' for j in range(len(feature_names))]}")
    print(f"  真实标签: {class_names[y_test[sample_idx]]}")
    print(f"  预测标签: {class_names[y_test_pred[sample_idx]]}")
    print(f"  预测概率: 拒绝={y_test_proba[sample_idx, 0]:.3f}, 批准={y_test_proba[sample_idx, 1]:.3f}")

# ==========================================
# 8. 模型应用示例
# ==========================================

print("\\n" + "=" * 40)
print("模型应用示例")
print("=" * 40)

# 创建几个假设的贷款申请案例
test_cases = [
    [25, 5, 720, 30, 50, 4],    # 案例1: 高收入，高信用评分
    [8, 2, 580, 80, 10, 2],     # 案例2: 低收入，低信用评分
    [15, 3, 650, 50, 25, 3],    # 案例3: 中等收入，中等信用评分
]

case_names = ['高质量申请者', '高风险申请者', '中等风险申请者']

print("贷款申请决策预测:")
for i, (case, name) in enumerate(zip(test_cases, case_names)):
    prediction = model.predict([case])[0]
    probability = model.predict_proba([case])[0]
    
    print(f"\\n{name}:")
    print(f"  申请特征: {dict(zip(feature_names, case))}")
    print(f"  决策结果: {class_names[prediction]}")
    print(f"  批准概率: {probability[1]:.3f} ({probability[1]*100:.1f}%)")
    print(f"  拒绝概率: {probability[0]:.3f} ({probability[0]*100:.1f}%)")

print("\\n程序运行完毕！")'''
    },

    # 神经网络算法配置
    'neural_network': {
        'title': '神经网络 (Neural Network)',
        'description': '模拟人脑神经元网络的深度学习算法，通过多层感知器实现复杂的非线性映射',
        'diagram': 'neural_network_diagram.png',
        'logic_flow': 'neural_network_flow.png',
        'category': 'deep_learning',
        'difficulty': 'intermediate',
        'template_code': '''# ==========================================
# 神经网络算法完整示例
# ==========================================

import numpy as np
import pandas as pd
import tensorflow as tf
from sklearn.datasets import make_classification
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
import matplotlib.pyplot as plt
import seaborn as sns
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau

# 设置中文字体和图形样式
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False
sns.set_style("whitegrid")

# 设置TensorFlow日志级别
tf.get_logger().setLevel('ERROR')

print("=" * 50)
print("神经网络分类算法演示")
print("=" * 50)
print(f"TensorFlow 版本: {tf.__version__}")

# ==========================================
# 1. 数据准备
# ==========================================

# 生成示例数据：客户行为分类数据
np.random.seed(42)
tf.random.set_seed(42)

# 生成更复杂的分类数据
X, y = make_classification(
    n_samples=2000,          # 样本数量
    n_features=15,           # 特征数量
    n_informative=10,        # 有用特征数量
    n_redundant=5,           # 冗余特征数量
    n_classes=3,             # 3分类问题
    n_clusters_per_class=2,  # 每个类别的簇数量
    class_sep=0.8,           # 类别分离度
    random_state=42
)

# 创建特征名称
feature_names = [f'特征_{i+1}' for i in range(X.shape[1])]
class_names = ['类别A', '类别B', '类别C']

print(f"数据集大小: {X.shape[0]} 个样本")
print(f"特征数量: {X.shape[1]} 个")
print(f"类别数量: {len(np.unique(y))} 个")

# 类别分布
unique, counts = np.unique(y, return_counts=True)
print(f"\\n类别分布:")
for i, (cls, count) in enumerate(zip(unique, counts)):
    print(f"  {class_names[i]}: {count} 个样本 ({count/len(y)*100:.1f}%)")

# ==========================================
# 2. 数据预处理
# ==========================================

# 数据分割
X_train, X_test, y_train, y_test = train_test_split(
    X, y, 
    test_size=0.2, 
    random_state=42, 
    stratify=y
)

# 再次分割训练集以获得验证集
X_train, X_val, y_train, y_val = train_test_split(
    X_train, y_train, 
    test_size=0.2, 
    random_state=42, 
    stratify=y_train
)

print(f"\\n数据分割结果:")
print(f"训练集: {X_train.shape[0]} 个样本")
print(f"验证集: {X_val.shape[0]} 个样本") 
print(f"测试集: {X_test.shape[0]} 个样本")

# 数据标准化
print("\\n正在进行数据标准化...")
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_val_scaled = scaler.transform(X_val)
X_test_scaled = scaler.transform(X_test)

print("数据标准化完成！")
print(f"标准化后特征范围: [{X_train_scaled.min():.2f}, {X_train_scaled.max():.2f}]")

# ==========================================
# 3. 构建神经网络模型
# ==========================================

print("\\n正在构建神经网络模型...")

# 定义模型架构
model = tf.keras.Sequential([
    # 输入层
    tf.keras.layers.Input(shape=(X.shape[1],)),
    
    # 第一隐藏层
    tf.keras.layers.Dense(128, activation='relu', name='hidden_1'),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.Dropout(0.3),
    
    # 第二隐藏层
    tf.keras.layers.Dense(64, activation='relu', name='hidden_2'),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.Dropout(0.3),
    
    # 第三隐藏层
    tf.keras.layers.Dense(32, activation='relu', name='hidden_3'),
    tf.keras.layers.BatchNormalization(),
    tf.keras.layers.Dropout(0.2),
    
    # 输出层（3分类，使用softmax激活）
    tf.keras.layers.Dense(3, activation='softmax', name='output')
])

# 编译模型
model.compile(
    optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
    loss='sparse_categorical_crossentropy',
    metrics=['accuracy']
)

# 显示模型结构
print("\\n模型结构:")
model.summary()

# ==========================================
# 4. 设置训练回调函数
# ==========================================

# 早停回调：验证损失不再改善时停止训练
early_stopping = EarlyStopping(
    monitor='val_loss',
    patience=15,
    restore_best_weights=True,
    verbose=1
)

# 学习率调度：验证损失不改善时降低学习率
reduce_lr = ReduceLROnPlateau(
    monitor='val_loss',
    factor=0.5,
    patience=8,
    min_lr=1e-6,
    verbose=1
)

callbacks = [early_stopping, reduce_lr]

# ==========================================
# 5. 模型训练
# ==========================================

print("\\n开始训练神经网络...")
print("=" * 40)

# 训练模型
history = model.fit(
    X_train_scaled, y_train,
    batch_size=32,
    epochs=100,
    validation_data=(X_val_scaled, y_val),
    callbacks=callbacks,
    verbose=1
)

print("\\n模型训练完成！")

# ==========================================
# 6. 模型评估
# ==========================================

# 预测
y_train_pred = np.argmax(model.predict(X_train_scaled, verbose=0), axis=1)
y_val_pred = np.argmax(model.predict(X_val_scaled, verbose=0), axis=1)
y_test_pred = np.argmax(model.predict(X_test_scaled, verbose=0), axis=1)

# 获取预测概率
y_test_proba = model.predict(X_test_scaled, verbose=0)

# 计算准确率
train_accuracy = accuracy_score(y_train, y_train_pred)
val_accuracy = accuracy_score(y_val, y_val_pred)
test_accuracy = accuracy_score(y_test, y_test_pred)

print("\\n" + "=" * 50)
print("模型评估结果")
print("=" * 50)
print(f"训练集准确率: {train_accuracy:.4f} ({train_accuracy*100:.2f}%)")
print(f"验证集准确率: {val_accuracy:.4f} ({val_accuracy*100:.2f}%)")
print(f"测试集准确率: {test_accuracy:.4f} ({test_accuracy*100:.2f}%)")

# 检查过拟合
if abs(train_accuracy - test_accuracy) > 0.1:
    print("\\n⚠️  警告: 可能存在过拟合现象")
else:
    print("\\n✅ 模型泛化性能良好")

# 详细分类报告
print("\\n详细分类报告 (测试集):")
print(classification_report(y_test, y_test_pred, 
                          target_names=class_names, 
                          digits=4))

# ==========================================
# 7. 结果可视化
# ==========================================

# 创建图形
fig, axes = plt.subplots(2, 3, figsize=(18, 12))
fig.suptitle('神经网络分类分析结果', fontsize=16, fontweight='bold')

# 子图1: 训练历史 - 损失
axes[0, 0].plot(history.history['loss'], label='训练损失', linewidth=2)
axes[0, 0].plot(history.history['val_loss'], label='验证损失', linewidth=2)
axes[0, 0].set_title('模型损失变化')
axes[0, 0].set_xlabel('训练轮次')
axes[0, 0].set_ylabel('损失值')
axes[0, 0].legend()
axes[0, 0].grid(True, alpha=0.3)

# 子图2: 训练历史 - 准确率
axes[0, 1].plot(history.history['accuracy'], label='训练准确率', linewidth=2)
axes[0, 1].plot(history.history['val_accuracy'], label='验证准确率', linewidth=2)
axes[0, 1].set_title('模型准确率变化')
axes[0, 1].set_xlabel('训练轮次')
axes[0, 1].set_ylabel('准确率')
axes[0, 1].legend()
axes[0, 1].grid(True, alpha=0.3)

# 子图3: 混淆矩阵
cm = confusion_matrix(y_test, y_test_pred)
sns.heatmap(cm, 
            annot=True, 
            fmt='d', 
            cmap='Blues',
            xticklabels=class_names,
            yticklabels=class_names,
            ax=axes[0, 2])
axes[0, 2].set_title('混淆矩阵')
axes[0, 2].set_xlabel('预测标签')
axes[0, 2].set_ylabel('真实标签')

# 子图4: 各类别准确率对比
accuracies = []
for i in range(3):
    class_mask = (y_test == i)
    if np.sum(class_mask) > 0:
        class_acc = accuracy_score(y_test[class_mask], y_test_pred[class_mask])
        accuracies.append(class_acc)
    else:
        accuracies.append(0)

axes[1, 0].bar(class_names, accuracies, color=['skyblue', 'lightgreen', 'lightcoral'])
axes[1, 0].set_title('各类别分类准确率')
axes[1, 0].set_ylabel('准确率')
axes[1, 0].set_ylim(0, 1)
for i, acc in enumerate(accuracies):
    axes[1, 0].text(i, acc + 0.01, f'{acc:.3f}', ha='center', va='bottom')
axes[1, 0].grid(True, alpha=0.3, axis='y')

# 子图5: 预测置信度分布
max_proba = np.max(y_test_proba, axis=1)
axes[1, 1].hist(max_proba, bins=20, alpha=0.7, color='purple', edgecolor='black')
axes[1, 1].axvline(x=np.mean(max_proba), color='red', linestyle='--', 
                   linewidth=2, label=f'平均置信度: {np.mean(max_proba):.3f}')
axes[1, 1].set_title('预测置信度分布')
axes[1, 1].set_xlabel('最大预测概率')
axes[1, 1].set_ylabel('样本数量')
axes[1, 1].legend()
axes[1, 1].grid(True, alpha=0.3)

# 子图6: 学习率变化（如果有）
if 'lr' in history.history:
    axes[1, 2].plot(history.history['lr'], linewidth=2, color='orange')
    axes[1, 2].set_title('学习率变化')
    axes[1, 2].set_xlabel('训练轮次')
    axes[1, 2].set_ylabel('学习率')
    axes[1, 2].set_yscale('log')
    axes[1, 2].grid(True, alpha=0.3)
else:
    # 如果没有学习率历史，显示训练进度
    epochs = len(history.history['loss'])
    axes[1, 2].plot(range(epochs), history.history['loss'], 'b-', linewidth=2, label='训练')
    axes[1, 2].plot(range(epochs), history.history['val_loss'], 'r-', linewidth=2, label='验证')
    axes[1, 2].set_title('训练进度')
    axes[1, 2].set_xlabel('训练轮次')
    axes[1, 2].set_ylabel('损失值')
    axes[1, 2].legend()
    axes[1, 2].grid(True, alpha=0.3)

# 调整子图间距
plt.tight_layout()

# 显示图形
plt.show()

# ==========================================
# 8. 模型解释性分析
# ==========================================

print("\\n" + "=" * 50)
print("模型解释性分析")
print("=" * 50)

# 分析预测置信度
high_confidence = max_proba > 0.9
medium_confidence = (max_proba >= 0.7) & (max_proba <= 0.9)
low_confidence = max_proba < 0.7

print(f"预测置信度分析:")
print(f"  高置信度 (>0.9): {np.sum(high_confidence)} 个样本 ({np.sum(high_confidence)/len(max_proba)*100:.1f}%)")
print(f"  中等置信度 (0.7-0.9): {np.sum(medium_confidence)} 个样本 ({np.sum(medium_confidence)/len(max_proba)*100:.1f}%)")
print(f"  低置信度 (<0.7): {np.sum(low_confidence)} 个样本 ({np.sum(low_confidence)/len(max_proba)*100:.1f}%)")

# 错误分析
incorrect_predictions = y_test != y_test_pred
print(f"\\n错误预测分析:")
print(f"总错误数: {np.sum(incorrect_predictions)} 个")
print(f"错误率: {np.sum(incorrect_predictions)/len(y_test)*100:.2f}%")

if np.sum(incorrect_predictions) > 0:
    error_confidence = max_proba[incorrect_predictions]
    print(f"错误预测的平均置信度: {np.mean(error_confidence):.3f}")

# ==========================================
# 9. 模型应用示例
# ==========================================

print("\\n" + "=" * 40)
print("模型应用示例")
print("=" * 40)

# 创建一些测试样本
test_samples = np.random.randn(5, X.shape[1])
test_samples_scaled = scaler.transform(test_samples)

# 进行预测
predictions = model.predict(test_samples_scaled, verbose=0)
predicted_classes = np.argmax(predictions, axis=1)

print("新样本分类预测:")
for i in range(len(test_samples)):
    print(f"\\n样本 {i+1}:")
    print(f"  预测类别: {class_names[predicted_classes[i]]}")
    print(f"  置信度: {np.max(predictions[i]):.4f}")
    print(f"  各类别概率:")
    for j, prob in enumerate(predictions[i]):
        print(f"    {class_names[j]}: {prob:.4f} ({prob*100:.1f}%)")

# ==========================================
# 10. 模型保存
# ==========================================

print("\\n" + "=" * 50)
print("模型保存")
print("=" * 50)

# 保存模型
model_path = 'neural_network_model.h5'
print(f"正在保存模型到: {model_path}")
model.save(model_path)
print("模型保存完成！")

# 保存标准化器
import joblib
scaler_path = 'scaler.pkl'
print(f"正在保存标准化器到: {scaler_path}")
joblib.dump(scaler, scaler_path)
print("标准化器保存完成！")

print("\\n程序运行完毕！")
print("\\n使用说明:")
print("1. 运行此程序进行神经网络训练和评估")
print("2. 查看训练过程中的损失和准确率变化")
print("3. 分析混淆矩阵了解分类效果")
print("4. 保存的模型可用于后续预测")'''
    },

    # K-Means聚类算法配置
    'kmeans': {
        'title': 'K-Means聚类',
        'description': '无监督学习中的聚类算法，将数据分成K个簇，每个簇内的数据点相似度较高',
        'diagram': 'kmeans_diagram.png',
        'logic_flow': 'kmeans_flow.png',
        'category': 'unsupervised_learning',
        'difficulty': 'beginner',
        'template_code': '''# ==========================================
# K-Means聚类算法完整示例
# ==========================================

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.datasets import make_blobs
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score, adjusted_rand_score, calinski_harabasz_score
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.decomposition import PCA

# 设置中文字体和图形样式
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False
sns.set_style("whitegrid")

print("=" * 50)
print("K-Means聚类算法演示")
print("=" * 50)

# ==========================================
# 1. 数据准备
# ==========================================

# 设置随机种子确保结果可重现
np.random.seed(42)

# 生成示例数据：客户购买行为数据
print("正在生成示例数据...")

# 方法1: 使用make_blobs生成聚类数据
X_blobs, y_true = make_blobs(
    n_samples=400,           # 样本数量
    centers=4,               # 真实聚类中心数量
    n_features=2,            # 特征维度
    random_state=42,
    cluster_std=1.2          # 聚类标准差
)

# 方法2: 生成更现实的客户数据
np.random.seed(42)
n_customers = 300

# 模拟客户特征：年龄、收入、消费频率、客单价
age = np.random.normal(35, 12, n_customers)
income = np.random.normal(8000, 3000, n_customers)
frequency = np.random.poisson(8, n_customers)
amount = np.random.exponential(200, n_customers)

# 创建客户数据
X_customers = np.column_stack([age, income, frequency, amount])
feature_names = ['年龄', '月收入(元)', '购买频率(次/月)', '平均消费(元/次)']

# 为演示选择2D数据（便于可视化）
X = X_blobs
print(f"数据集大小: {X.shape[0]} 个样本")
print(f"特征维度: {X.shape[1]} 维")
print(f"真实聚类数: {len(np.unique(y_true))} 个")

# 数据标准化
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)
print("\\n数据标准化完成")

# 显示数据基本统计信息
print("\\n数据概览:")
df = pd.DataFrame(X, columns=['特征1', '特征2'])
print(df.describe().round(2))

# ==========================================
# 2. 确定最优聚类数K
# ==========================================

print("\\n" + "=" * 40)
print("寻找最优聚类数K")
print("=" * 40)

# 使用肘部法则和轮廓系数
k_range = range(2, 11)
inertias = []           # 惯性（簇内平方和）
silhouette_scores = []  # 轮廓系数
calinski_scores = []    # Calinski-Harabasz指数

print("正在计算不同K值的聚类效果...")
for k in k_range:
    # 执行K-Means聚类
    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
    cluster_labels = kmeans.fit_predict(X_scaled)
    
    # 计算评估指标
    inertias.append(kmeans.inertia_)
    
    # 轮廓系数（越接近1越好）
    sil_score = silhouette_score(X_scaled, cluster_labels)
    silhouette_scores.append(sil_score)
    
    # Calinski-Harabasz指数（越大越好）
    ch_score = calinski_harabasz_score(X_scaled, cluster_labels)
    calinski_scores.append(ch_score)
    
    print(f"K={k}: 惯性={kmeans.inertia_:.2f}, 轮廓系数={sil_score:.3f}, CH指数={ch_score:.2f}")

# 找到最优K值
optimal_k_silhouette = k_range[np.argmax(silhouette_scores)]
optimal_k_ch = k_range[np.argmax(calinski_scores)]

print(f"\\n推荐的聚类数:")
print(f"  基于轮廓系数: K = {optimal_k_silhouette}")
print(f"  基于CH指数: K = {optimal_k_ch}")

# 选择最终的K值
final_k = optimal_k_silhouette
print(f"\\n选择K = {final_k} 进行最终聚类")

# ==========================================
# 3. 执行K-Means聚类
# ==========================================

print("\\n" + "=" * 40)
print("执行K-Means聚类")
print("=" * 40)

# 创建K-Means模型
kmeans_final = KMeans(
    n_clusters=final_k,
    random_state=42,
    n_init=10,              # 不同初始化次数
    max_iter=300,           # 最大迭代次数
    tol=1e-4               # 收敛阈值
)

# 执行聚类
print("正在执行K-Means聚类...")
cluster_labels = kmeans_final.fit_predict(X_scaled)
cluster_centers = kmeans_final.cluster_centers_

print(f"聚类完成！")
print(f"收敛迭代次数: {kmeans_final.n_iter_}")
print(f"最终惯性: {kmeans_final.inertia_:.2f}")

# ==========================================
# 4. 聚类结果评估
# ==========================================

print("\\n" + "=" * 40)
print("聚类结果评估")
print("=" * 40)

# 计算评估指标
final_silhouette = silhouette_score(X_scaled, cluster_labels)
final_ch = calinski_harabasz_score(X_scaled, cluster_labels)

# 如果有真实标签，计算调整兰德指数
if 'y_true' in locals():
    ari_score = adjusted_rand_score(y_true, cluster_labels)
    print(f"调整兰德指数 (ARI): {ari_score:.4f}")

print(f"轮廓系数: {final_silhouette:.4f}")
print(f"Calinski-Harabasz指数: {final_ch:.2f}")

# 分析每个聚类的大小
unique_labels, label_counts = np.unique(cluster_labels, return_counts=True)
print(f"\\n各聚类大小:")
for i, (label, count) in enumerate(zip(unique_labels, label_counts)):
    percentage = count / len(cluster_labels) * 100
    print(f"  聚类 {label}: {count} 个样本 ({percentage:.1f}%)")

# ==========================================
# 5. 聚类结果可视化
# ==========================================

print("\\n正在生成可视化图表...")

# 创建图形
fig, axes = plt.subplots(2, 3, figsize=(18, 12))
fig.suptitle('K-Means聚类分析结果', fontsize=16, fontweight='bold')

# 子图1: 原始数据散点图
if 'y_true' in locals():
    scatter1 = axes[0, 0].scatter(X[:, 0], X[:, 1], c=y_true, cmap='Set1', alpha=0.7, s=50)
    axes[0, 0].set_title('原始数据（真实聚类）')
else:
    axes[0, 0].scatter(X[:, 0], X[:, 1], alpha=0.7, s=50, color='gray')
    axes[0, 0].set_title('原始数据')
axes[0, 0].set_xlabel('特征1')
axes[0, 0].set_ylabel('特征2')
axes[0, 0].grid(True, alpha=0.3)

# 子图2: K-Means聚类结果
colors = ['red', 'blue', 'green', 'purple', 'orange', 'brown', 'pink', 'gray', 'olive', 'cyan']
for i in range(final_k):
    cluster_points = X[cluster_labels == i]
    axes[0, 1].scatter(cluster_points[:, 0], cluster_points[:, 1], 
                      c=colors[i % len(colors)], label=f'聚类 {i}', alpha=0.7, s=50)

# 绘制聚类中心
centers_original = scaler.inverse_transform(cluster_centers)
axes[0, 1].scatter(centers_original[:, 0], centers_original[:, 1], 
                  c='black', marker='x', s=200, linewidths=3, label='聚类中心')
axes[0, 1].set_title(f'K-Means聚类结果 (K={final_k})')
axes[0, 1].set_xlabel('特征1')
axes[0, 1].set_ylabel('特征2')
axes[0, 1].legend()
axes[0, 1].grid(True, alpha=0.3)

# 子图3: 肘部法则
axes[0, 2].plot(k_range, inertias, 'bo-', linewidth=2, markersize=8)
axes[0, 2].set_title('肘部法则确定最优K值')
axes[0, 2].set_xlabel('聚类数量 K')
axes[0, 2].set_ylabel('惯性 (簇内平方和)')
axes[0, 2].grid(True, alpha=0.3)

# 标记选择的K值
axes[0, 2].axvline(x=final_k, color='red', linestyle='--', alpha=0.7, label=f'选择的K={final_k}')
axes[0, 2].legend()

# 子图4: 轮廓系数对比
axes[1, 0].plot(k_range, silhouette_scores, 'go-', linewidth=2, markersize=8)
axes[1, 0].set_title('轮廓系数随K值变化')
axes[1, 0].set_xlabel('聚类数量 K')
axes[1, 0].set_ylabel('轮廓系数')
axes[1, 0].grid(True, alpha=0.3)
axes[1, 0].axvline(x=final_k, color='red', linestyle='--', alpha=0.7)

# 子图5: 聚类大小分布
axes[1, 1].bar(range(final_k), label_counts, color=colors[:final_k], alpha=0.7)
axes[1, 1].set_title('各聚类大小分布')
axes[1, 1].set_xlabel('聚类编号')
axes[1, 1].set_ylabel('样本数量')
axes[1, 1].set_xticks(range(final_k))
axes[1, 1].grid(True, alpha=0.3, axis='y')

# 在柱状图上添加数值标签
for i, count in enumerate(label_counts):
    axes[1, 1].text(i, count + 1, str(count), ha='center', va='bottom')

# 子图6: CH指数对比
axes[1, 2].plot(k_range, calinski_scores, 'mo-', linewidth=2, markersize=8)
axes[1, 2].set_title('Calinski-Harabasz指数随K值变化')
axes[1, 2].set_xlabel('聚类数量 K')
axes[1, 2].set_ylabel('CH指数')
axes[1, 2].grid(True, alpha=0.3)
axes[1, 2].axvline(x=final_k, color='red', linestyle='--', alpha=0.7)

# 调整子图间距
plt.tight_layout()

# 显示图形
plt.show()

# ==========================================
# 6. 聚类特征分析
# ==========================================

print("\\n" + "=" * 40)
print("聚类特征分析")
print("=" * 40)

# 分析每个聚类的特征
print("各聚类中心特征（标准化后）:")
centers_df = pd.DataFrame(cluster_centers, 
                         columns=['特征1', '特征2'],
                         index=[f'聚类{i}' for i in range(final_k)])
print(centers_df.round(3))

print("\\n各聚类中心特征（原始尺度）:")
centers_original_df = pd.DataFrame(centers_original,
                                  columns=['特征1', '特征2'],
                                  index=[f'聚类{i}' for i in range(final_k)])
print(centers_original_df.round(2))

# 计算每个聚类内的统计信息
print("\\n各聚类内部统计信息:")
for i in range(final_k):
    cluster_data = X[cluster_labels == i]
    print(f"\\n聚类 {i} (样本数: {len(cluster_data)}):")
    print(f"  特征1: 均值={np.mean(cluster_data[:, 0]):.2f}, 标准差={np.std(cluster_data[:, 0]):.2f}")
    print(f"  特征2: 均值={np.mean(cluster_data[:, 1]):.2f}, 标准差={np.std(cluster_data[:, 1]):.2f}")

# ==========================================
# 7. 聚类稳定性分析
# ==========================================

print("\\n" + "=" * 40)
print("聚类稳定性分析")
print("=" * 40)

# 多次运行聚类分析稳定性
print("正在进行聚类稳定性测试...")
stability_scores = []
n_runs = 10

for run in range(n_runs):
    kmeans_test = KMeans(n_clusters=final_k, random_state=run, n_init=10)
    labels_test = kmeans_test.fit_predict(X_scaled)
    
    # 计算与原始聚类结果的一致性
    ari = adjusted_rand_score(cluster_labels, labels_test)
    stability_scores.append(ari)

avg_stability = np.mean(stability_scores)
std_stability = np.std(stability_scores)

print(f"聚类稳定性评估 ({n_runs} 次运行):")
print(f"  平均ARI得分: {avg_stability:.4f}")
print(f"  标准差: {std_stability:.4f}")

if avg_stability > 0.8:
    print("  稳定性评价: 优秀 ✅")
elif avg_stability > 0.6:
    print("  稳定性评价: 良好 ✅")
else:
    print("  稳定性评价: 需要注意 ⚠️")

# ==========================================
# 8. 实际应用示例
# ==========================================

print("\\n" + "=" * 40)
print("实际应用示例")
print("=" * 40)

# 模拟新客户数据进行聚类预测
new_customers = np.array([
    [2.5, 1.0],    # 新客户1
    [-1.5, -2.0],  # 新客户2
    [0.5, 3.0],    # 新客户3
    [-2.0, 1.5],   # 新客户4
])

# 标准化新客户数据
new_customers_scaled = scaler.transform(new_customers)

# 预测聚类标签
predicted_clusters = kmeans_final.predict(new_customers_scaled)

# 计算到各聚类中心的距离
distances = kmeans_final.transform(new_customers_scaled)

print("新客户聚类预测:")
for i, (customer, cluster, dist_array) in enumerate(zip(new_customers, predicted_clusters, distances)):
    print(f"\\n新客户 {i+1}:")
    print(f"  原始特征: [特征1={customer[0]:.2f}, 特征2={customer[1]:.2f}]")
    print(f"  预测聚类: 聚类 {cluster}")
    print(f"  到聚类中心距离: {dist_array[cluster]:.3f}")
    print(f"  到各聚类中心距离: {[f'{d:.3f}' for d in dist_array]}")

# ==========================================
# 9. 业务洞察和建议
# ==========================================

print("\\n" + "=" * 50)
print("业务洞察和建议")
print("=" * 50)

# 基于聚类结果提供业务建议
cluster_descriptions = []
for i in range(final_k):
    center = centers_original[i]
    size = label_counts[i]
    percentage = size / len(cluster_labels) * 100
    
    description = f"聚类 {i} ({size}个样本, {percentage:.1f}%)："
    description += f"\\n  特征1中心值: {center[0]:.2f}"
    description += f"\\n  特征2中心值: {center[1]:.2f}"
    
    # 根据特征值提供业务解释（这里是示例）
    if center[0] > 1 and center[1] > 1:
        description += "\\n  特点: 高价值客户群体"
        description += "\\n  建议: 提供VIP服务，重点维护"
    elif center[0] < -1 and center[1] < -1:
        description += "\\n  特点: 潜在价值客户群体"
        description += "\\n  建议: 通过营销活动提升活跃度"
    else:
        description += "\\n  特点: 一般客户群体"
        description += "\\n  建议: 标准化服务，寻找提升机会"
    
    cluster_descriptions.append(description)
    print(description)
    print()

# ==========================================
# 10. 模型保存和部署
# ==========================================

print("=" * 50)
print("模型保存和部署")
print("=" * 50)

# 保存K-Means模型和标准化器
import joblib

# 保存聚类模型
model_filename = 'kmeans_model.pkl'
joblib.dump(kmeans_final, model_filename)
print(f"K-Means模型已保存到: {model_filename}")

# 保存标准化器
scaler_filename = 'kmeans_scaler.pkl'
joblib.dump(scaler, scaler_filename)
print(f"标准化器已保存到: {scaler_filename}")

# 保存聚类结果
results = {
    'cluster_labels': cluster_labels,
    'cluster_centers': cluster_centers,
    'optimal_k': final_k,
    'silhouette_score': final_silhouette,
    'ch_score': final_ch,
    'cluster_descriptions': cluster_descriptions
}

results_filename = 'clustering_results.pkl'
joblib.dump(results, results_filename)
print(f"聚类结果已保存到: {results_filename}")

# ==========================================
# 11. 使用保存的模型进行预测
# ==========================================

print("\\n" + "=" * 40)
print("模型加载和预测示例")
print("=" * 40)

# 演示如何加载模型进行预测
def predict_customer_cluster(customer_features, model_path, scaler_path):
    """
    使用保存的模型预测新客户的聚类
    
    参数:
        customer_features: 客户特征数组
        model_path: 模型文件路径
        scaler_path: 标准化器文件路径
    
    返回:
        预测的聚类标签和相关信息
    """
    # 加载模型和标准化器
    loaded_model = joblib.load(model_path)
    loaded_scaler = joblib.load(scaler_path)
    
    # 标准化特征
    features_scaled = loaded_scaler.transform([customer_features])
    
    # 预测聚类
    cluster = loaded_model.predict(features_scaled)[0]
    distances = loaded_model.transform(features_scaled)[0]
    
    return cluster, distances

# 使用示例
test_customer = [1.0, 2.0]
try:
    predicted_cluster, cluster_distances = predict_customer_cluster(
        test_customer, model_filename, scaler_filename
    )
    
    print(f"测试客户预测:")
    print(f"  输入特征: {test_customer}")
    print(f"  预测聚类: 聚类 {predicted_cluster}")
    print(f"  到聚类中心距离: {cluster_distances[predicted_cluster]:.3f}")
    
except Exception as e:
    print(f"预测时出现错误: {e}")

# ==========================================
# 12. 总结和性能评估
# ==========================================

print("\\n" + "=" * 50)
print("聚类分析总结")
print("=" * 50)

print(f"✅ K-Means聚类分析完成")
print(f"📊 数据概况:")
print(f"   - 样本数量: {X.shape[0]}")
print(f"   - 特征维度: {X.shape[1]}")
print(f"   - 最优聚类数: {final_k}")

print(f"\\n📈 聚类质量评估:")
print(f"   - 轮廓系数: {final_silhouette:.4f}")
print(f"   - CH指数: {final_ch:.2f}")
print(f"   - 聚类稳定性: {avg_stability:.4f}")

print(f"\\n🎯 主要发现:")
print(f"   - 数据被成功分为 {final_k} 个不同的群体")
print(f"   - 各聚类大小相对均衡")
print(f"   - 聚类结果具有良好的稳定性")

print(f"\\n💡 应用价值:")
print(f"   - 可用于客户细分和个性化服务")
print(f"   - 支持精准营销策略制定")
print(f"   - 帮助识别不同客户群体特征")

print(f"\\n🔧 模型部署:")
print(f"   - 模型已保存，可直接用于生产环境")
print(f"   - 支持新数据的实时聚类预测")
print(f"   - 可与业务系统集成使用")

print("\\n程序运行完毕！")
print("\\n使用建议:")
print("1. 根据业务需求调整聚类数量K")
print("2. 尝试不同的特征组合和预处理方法")
print("3. 定期重新训练模型以适应数据变化")
print("4. 结合业务专家知识解释聚类结果")'''
    }
}
def save_custom_algorithms():
    custom_algos = {k: v for k, v in AI_ALGORITHMS.items() if k.startswith('custom_')}
    with open(CUSTOM_ALGO_PATH, 'w', encoding='utf-8') as f:
        json.dump(custom_algos, f, ensure_ascii=False, indent=2)

def load_custom_algorithms():
    if os.path.exists(CUSTOM_ALGO_PATH):
        with open(CUSTOM_ALGO_PATH, 'r', encoding='utf-8') as f:
            custom_algos = json.load(f)
            AI_ALGORITHMS.update(custom_algos)
            
            
def is_safe_id(s):
    """
    检查算法ID是否安全（只允许字母、数字、下划线）
    """
    return bool(re.fullmatch(r'[A-Za-z0-9_]+', s))

def is_safe_filename(filename):
    """
    检查文件名是否安全（不含路径分隔符和..）
    """
    return '/' not in filename and '\\' not in filename and '..' not in filename and filename != ''

def load_user_notice():
    """
    加载用户需知文本
    """
    notice_path = os.path.join('static', 'notice', 'user_notice.txt')
    if os.path.exists(notice_path):
        with open(notice_path, 'r', encoding='utf-8') as f:
            return f.read()
    return "用户需知文件未找到。"

# 在应用启动时加载
load_custom_algorithms()

# ================================
# 路由函数定义
# ================================

@app.route('/')
def index():
    """
    主页路由函数
    显示所有可用的AI算法选项和已上传文件
    """
    try:
        uploaded_files = {}
        for alg_id in AI_ALGORITHMS.keys():
            folder = os.path.join(app.config['UPLOAD_FOLDER'], alg_id)
            if os.path.exists(folder):
                files = [f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))]
                if files:
                    uploaded_files[alg_id] = files
        update_log = load_update_log()
        user_notice = load_user_notice()
        show_notice = not session.get('user_notice_agreed', False)
        return render_template(
            'index.html',
            algorithms=AI_ALGORITHMS,
            uploaded_files=uploaded_files,
            update_log=update_log,
            user_notice=user_notice,
            show_notice=show_notice
        )
    except Exception as e:
        flash(f'页面加载出错: {str(e)}', 'error')
        return render_template('index.html', algorithms={}, uploaded_files={}, update_log=[], user_notice="用户需知文件未找到。")


@app.route('/algorithm/<algorithm_id>')
def algorithm_detail(algorithm_id):
    """
    算法详情页路由函数
    显示特定算法的详细信息、示意图、流程图和代码模板
    """
    if not is_safe_id(algorithm_id) or algorithm_id not in AI_ALGORITHMS:
        flash('请求的算法不存在或ID非法！', 'error')
        return redirect(url_for('index'))
    try:
        algorithm = AI_ALGORITHMS[algorithm_id]
        # 检查算法图片文件是否存在
        diagram_exists = bool(algorithm.get('diagram')) and os.path.exists(os.path.join('static', 'images', algorithm['diagram']))
        flow_exists = bool(algorithm.get('logic_flow')) and os.path.exists(os.path.join('static', 'images', algorithm['logic_flow']))
        algorithm['diagram_exists'] = diagram_exists
        algorithm['flow_exists'] = flow_exists
        # 自动查找本地算法解释文件（任意格式）
        explanation_dir = os.path.join('static', 'explanations')
        pattern = os.path.join(explanation_dir, f'{algorithm_id}.*')
        explanation_files = glob.glob(pattern)
        algorithm['explanation_files'] = [os.path.basename(f) for f in explanation_files]
        # 如果有txt则读取文本内容
        txt_file = os.path.join(explanation_dir, f'{algorithm_id}.txt')
        if os.path.exists(txt_file):
            with open(txt_file, 'r', encoding='utf-8') as f:
                algorithm['explanation'] = f.read()
        elif not algorithm.get('explanation'):
            algorithm['explanation'] = None
        return render_template('algorithm_detail.html', algorithm=algorithm, algorithm_id=algorithm_id)
    except Exception as e:
        flash(f'算法页面加载出错: {str(e)}', 'error')
        return redirect(url_for('index'))


@app.route('/upload/<algorithm_id>', methods=['POST'])
def upload_file(algorithm_id):
    if not is_safe_id(algorithm_id) or algorithm_id not in AI_ALGORITHMS:
        flash('算法不存在或ID非法！', 'error')
        return redirect(url_for('index'))

    # 检查是否有文件在请求中
    if 'file' not in request.files:
        flash('没有选择文件！请选择一个文件后再上传。', 'error')
        return redirect(url_for('algorithm_detail', algorithm_id=algorithm_id))

    file = request.files['file']

    # 检查文件名是否为空
    if file.filename == '':
        flash('没有选择文件！请选择一个文件后再上传。', 'error')
        return redirect(url_for('algorithm_detail', algorithm_id=algorithm_id))

    try:
        # 检查文件类型是否允许
        if file and allowed_file(file.filename):
            # 安全处理文件名
            filename = secure_filename(file.filename)
            if not is_safe_filename(filename):
                flash('非法文件名！', 'error')
                return redirect(url_for('algorithm_detail', algorithm_id=algorithm_id))
            # 创建算法文件夹（修复未定义问题）
            algorithm_folder = create_algorithm_folder(algorithm_id)
            # 保存文件
            file.save(os.path.join(algorithm_folder, filename))

            # 获取文件大小
            file_size = os.path.getsize(os.path.join(algorithm_folder, filename))

            # 记录上传活动
            log_upload_activity(algorithm_id, filename, file_size)

            # 成功提示
            flash(f'文件 "{filename}" 上传成功！', 'success')

        else:
            # 不支持的文件类型
            allowed_ext_str = ', '.join(ALLOWED_EXTENSIONS)
            flash(f'不支持的文件类型！支持的格式: {allowed_ext_str}', 'error')

    except Exception as e:
        # 上传过程中的错误处理
        flash(f'文件上传失败: {str(e)}', 'error')

    return redirect(url_for('algorithm_detail', algorithm_id=algorithm_id))


@app.route('/get_template/<algorithm_id>')
def get_template(algorithm_id):
    """
    获取算法模板代码的API路由
    
    参数:
        algorithm_id (str): 算法标识符
    
    返回:
        str: HTML格式的代码模板
    """
    if algorithm_id not in AI_ALGORITHMS:
        return "算法不存在", 404
    
    try:
        algorithm = AI_ALGORITHMS[algorithm_id]
        # 返回格式化的代码
        return f"""
        <div class="code-template-response">
            <h6>代码模板 - {algorithm['title']}</h6>
            <pre><code class="language-python">{algorithm['template_code']}</code></pre>
        </div>
        """
    except Exception as e:
        return f"获取模板失败: {str(e)}", 500


@app.route('/api/algorithms')
def api_algorithms():
    """
    API路由：获取所有算法信息（JSON格式）
    用于前端JavaScript或其他应用调用
    
    返回:
        JSON: 包含所有算法信息的JSON响应
    """
    try:
        # 简化算法信息用于API响应
        simplified_algorithms = {}
        for alg_id, alg_info in AI_ALGORITHMS.items():
            simplified_algorithms[alg_id] = {
                'title': alg_info['title'],
                'description': alg_info['description'],
                'category': alg_info.get('category', 'unknown'),
                'difficulty': alg_info.get('difficulty', 'unknown')
            }
        
        return simplified_algorithms
    except Exception as e:
        return {'error': str(e)}, 500


@app.route('/health')
def health_check():
    """
    健康检查路由
    用于检查应用是否正常运行
    
    返回:
        JSON: 应用状态信息
    """
    return {
        'status': 'healthy',
        'algorithms_count': len(AI_ALGORITHMS),
        'upload_folder': app.config['UPLOAD_FOLDER'],
        'timestamp': datetime.now().isoformat()
    }


@app.route('/add_algorithm', methods=['POST'])
def add_algorithm():
    """
    添加新算法路由（支持文件上传，可选）
    """
    title = request.form.get('title')
    description = request.form.get('description')
    explanation = request.form.get('explanation')
    template_code = request.form.get('template_code')
    algorithm_id = f"custom_{len(AI_ALGORITHMS)+1}"

    images_folder = os.path.join('static', 'images')
    explanations_folder = os.path.join('static', 'explanations')
    templates_folder = os.path.join('static', 'templates')
    os.makedirs(images_folder, exist_ok=True)
    os.makedirs(explanations_folder, exist_ok=True)
    os.makedirs(templates_folder, exist_ok=True)

    # 处理算法解释文件
    explanation_file = request.files.get('explanation_file')
    explanation_files = []
    explanation_filename = ''
    if explanation_file and explanation_file.filename:
        safe_name = secure_filename(explanation_file.filename)
        if not is_safe_filename(safe_name):
            flash('非法解释文件名！', 'error')
            return redirect(url_for('index'))
        ext = os.path.splitext(safe_name)[1]
        explanation_filename = f"{algorithm_id}{ext}"
        exp_path = os.path.join(explanations_folder, explanation_filename)
        explanation_file.save(exp_path)
        explanation_files.append(explanation_filename)
        if ext.lower() == '.txt':
            with open(exp_path, 'r', encoding='utf-8') as f:
                explanation = f.read()

    # 处理代码模板文件
    template_file = request.files.get('template_file')
    template_filename = ''
    if template_file and template_file.filename:
        safe_name = secure_filename(template_file.filename)
        if not is_safe_filename(safe_name):
            flash('非法代码模板文件名！', 'error')
            return redirect(url_for('index'))
        ext = os.path.splitext(safe_name)[1]
        template_filename = f"{algorithm_id}{ext}"
        tpl_path = os.path.join(templates_folder, template_filename)
        template_file.save(tpl_path)
        if ext.lower() in ['.txt', '.py']:
            with open(tpl_path, 'r', encoding='utf-8') as f:
                template_code = f.read()

    # 处理算法图片
    diagram_file = request.files.get('diagram_file')
    diagram_filename = ''
    if diagram_file and diagram_file.filename:
        safe_name = secure_filename(diagram_file.filename)
        if not is_safe_filename(safe_name):
            flash('非法算法图片文件名！', 'error')
            return redirect(url_for('index'))
        ext = os.path.splitext(safe_name)[1]
        diagram_filename = f"{algorithm_id}_diagram{ext}"
        diagram_path = os.path.join(images_folder, diagram_filename)
        diagram_file.save(diagram_path)

    # 处理流程图图片
    flow_file = request.files.get('flow_file')
    flow_filename = ''
    if flow_file and flow_file.filename:
        safe_name = secure_filename(flow_file.filename)
        if not is_safe_filename(safe_name):
            flash('非法流程图文件名！', 'error')
            return redirect(url_for('index'))
        ext = os.path.splitext(safe_name)[1]
        flow_filename = f"{algorithm_id}_flow{ext}"
        flow_path = os.path.join(images_folder, flow_filename)
        flow_file.save(flow_path)

    AI_ALGORITHMS[algorithm_id] = {
        'title': title,
        'description': description,
        'explanation': explanation,
        'diagram': diagram_filename,
        'logic_flow': flow_filename,
        'category': 'custom',
        'difficulty': 'custom',
        'template_code': template_code
    }
    save_custom_algorithms()  # 新增后保存
    flash(f'算法 \"{title}\" 添加成功！', 'success')
    return redirect(url_for('index'))


@app.route('/delete_file/<algorithm_id>/<filename>', methods=['POST'])
def delete_file(algorithm_id, filename):
    if not is_safe_id(algorithm_id) or not is_safe_filename(filename):
        flash('非法文件名或算法ID！', 'error')
        return redirect(url_for('index'))
    folder = os.path.join(app.config['UPLOAD_FOLDER'], algorithm_id)
    file_path = os.path.join(folder, filename)
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            flash(f'文件 "{filename}" 已成功删除。', 'success')
        else:
            flash(f'文件 "{filename}" 不存在。', 'error')
    except Exception as e:
        flash(f'删除文件失败: {str(e)}', 'error')
    return redirect(url_for('index'))


@app.route('/delete_algorithm/<algorithm_id>', methods=['POST'])
def delete_algorithm(algorithm_id):
    if not is_safe_id(algorithm_id) or not algorithm_id.startswith('custom_') or algorithm_id not in AI_ALGORITHMS:
        flash('只能删除自定义算法且ID必须合法！', 'error')
        return redirect(url_for('index'))

    # 删除相关图片、解释、模板文件
    diagram = AI_ALGORITHMS[algorithm_id].get('diagram')
    logic_flow = AI_ALGORITHMS[algorithm_id].get('logic_flow')
    explanation_dir = os.path.join('static', 'explanations')
    templates_dir = os.path.join('static', 'templates')
    images_dir = os.path.join('static', 'images')

    # 删除图片
    if diagram:
        diagram_path = os.path.join(images_dir, diagram)
        if os.path.exists(diagram_path):
            os.remove(diagram_path)
    if logic_flow:
        flow_path = os.path.join(images_dir, logic_flow)
        if os.path.exists(flow_path):
            os.remove(flow_path)
    # 删除解释文件
    for f in glob.glob(os.path.join(explanation_dir, f'{algorithm_id}.*')):
        os.remove(f)
    # 删除代码模板文件
    for f in glob.glob(os.path.join(templates_dir, f'{algorithm_id}.*')):
        os.remove(f)
    # 删除上传文件夹
    upload_folder = os.path.join(app.config['UPLOAD_FOLDER'], algorithm_id)
    if os.path.exists(upload_folder):
        for file in os.listdir(upload_folder):
            os.remove(os.path.join(upload_folder, file))
        os.rmdir(upload_folder)

    # 从算法列表中移除
    del AI_ALGORITHMS[algorithm_id]
    save_custom_algorithms()  # ★★★ 删除后立即保存
    flash('自定义算法已删除。', 'success')
    return redirect(url_for('index'))


@app.route('/user_notice_action', methods=['POST'])
def user_notice_action():
    action = request.form.get('action')
    if action == 'agree':
        session['user_notice_agreed'] = True
        return jsonify({'status': 'ok'})
    else:
        session.pop('user_notice_agreed', None)  # 删除同意标记
        return jsonify({'status': 'refused'})


# ================================
# 错误处理
# ================================

@app.errorhandler(404)
def not_found_error(error):
    flash('请求的页面不存在！', 'error')
    return render_template('index.html'), 404

@app.errorhandler(413)
def too_large_error(error):
    flash('文件太大！请选择小于16MB的文件。', 'error')
    return render_template('index.html'), 413

@app.errorhandler(500)
def internal_error(error):
    flash('服务器内部错误，请稍后重试！', 'error')
    return render_template('index.html'), 500


# ================================
# 更新日志管理
# ================================

def load_update_log():
    if os.path.exists(UPDATE_LOG_PATH):
        with open(UPDATE_LOG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []

def add_update_log(date, content):
    logs = load_update_log()
    logs.insert(0, {"date": date, "content": content})
    with open(UPDATE_LOG_PATH, 'w', encoding='utf-8') as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)

# ================================
# 应用启动
# ================================

if __name__ == '__main__':
    """
    应用主入口
    配置和启动Flask开发服务器
    """
    # 创建必要的目录
    os.makedirs('static/images', exist_ok=True)
    os.makedirs('static/css', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    
    # 打印启动信息
    print("=" * 60)
    print("🚀 AI学习辅助网站平台启动中...")
    print("=" * 60)
    print(f"📁 上传文件夹: {UPLOAD_FOLDER}")
    print(f"📊 支持的算法数量: {len(AI_ALGORITHMS)}")
    print(f"📎 支持的文件格式: {', '.join(ALLOWED_EXTENSIONS)}")
    print(f"💾 最大文件大小: {app.config['MAX_CONTENT_LENGTH'] // (1024*1024)}MB")
    print("=" * 60)
    print("🌐 访问地址: http://localhost:5000")
    print("📖 API文档: http://localhost:5000/api/algorithms")
    print("❤️  健康检查: http://localhost:5000/health")
    print("=" * 60)
    
    # 启动开发服务器
    # 注意：在生产环境中，应使用WSGI服务器如Gunicorn
    app.run(
        debug=True,          # 开发模式，自动重载
        host='0.0.0.0',      # 允许外部访问
        port=5000,           # 端口号
        threaded=True        # 启启用多线程
    )