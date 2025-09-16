import os
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from functools import wraps
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///knowledge_base.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'mp4', 'jpg', 'jpeg', 'png', 'zip', 'rar', 'exe'}

# 确保上传文件夹存在
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

# 管理员装饰器
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_logged_in' not in session:
            flash('请先登录管理员账户', 'danger')
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# 检查文件是否允许上传
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# 产品分类模型
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    products = db.relationship('Product', backref='category', lazy=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Category {self.name}>'

# 产品模型
class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    model = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    image_filename = db.Column(db.String(200), nullable=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    resources = db.relationship('Resource', backref='product', lazy=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Product {self.name} {self.model}>'

# 资源模型（文件、视频等）
class Resource(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    filename = db.Column(db.String(200), nullable=False)
    resource_type = db.Column(db.String(50), nullable=False)  # 文件类型：产品介绍、使用指导、操作视频、软件包
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # 定义允许的资源类型
    @staticmethod
    def allowed_types():
        return ['产品介绍', '使用指导', '操作视频', '软件包']

    def __repr__(self):
        return f'<Resource {self.name}>'

# 管理员模型
class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(100), nullable=False)  # 实际应用中应存储哈希密码
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Admin {self.username}>'

# 主页
@app.route('/')
def index():
    categories = Category.query.all()
    selected_category_id = request.args.get('category')
    
    if selected_category_id:
        products = Product.query.filter_by(category_id=selected_category_id).all()
        selected_category = Category.query.get(selected_category_id)
    else:
        # 默认显示第一个分类的产品
        if categories:
            products = Product.query.filter_by(category_id=categories[0].id).all()
            selected_category = categories[0]
        else:
            products = []
            selected_category = None
    
    return render_template('index.html', categories=categories, products=products, selected_category=selected_category)

# 搜索功能
@app.route('/search')
def search():
    query = request.args.get('query', '')
    categories = Category.query.all()
    
    if query:
        products = Product.query.filter(
            (Product.name.ilike(f'%{query}%')) | 
            (Product.model.ilike(f'%{query}%')) | 
            (Product.description.ilike(f'%{query}%'))
        ).all()
    else:
        products = []
    
    return render_template('search.html', categories=categories, products=products, query=query)

# 产品详情页
@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    all_resources = Resource.query.filter_by(product_id=product_id).all()
    categories = Category.query.all()
    
    # 按资源类型分组
    resource_categories = {}
    for resource_type in Resource.allowed_types():
        resource_categories[resource_type] = [
            res for res in all_resources if res.resource_type == resource_type
        ]
    
    return render_template(
        'product_detail.html', 
        product=product, 
        resource_categories=resource_categories,
        categories=categories
    )

# 下载资源
@app.route('/download/<filename>')
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

# 管理员登录
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        admin = Admin.query.filter_by(username=username, password=password).first()
        
        if admin:
            session['admin_logged_in'] = True
            session['admin_id'] = admin.id
            flash('登录成功', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('用户名或密码错误', 'danger')
    
    return render_template('admin/login.html')

# 管理员登出
@app.route('/admin/logout')
@admin_required
def admin_logout():
    session.pop('admin_logged_in', None)
    session.pop('admin_id', None)
    flash('已成功登出', 'success')
    return redirect(url_for('index'))

# 管理员仪表盘
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    categories_count = Category.query.count()
    products_count = Product.query.count()
    resources_count = Resource.query.count()
    return render_template('admin/dashboard.html', 
                          categories_count=categories_count, 
                          products_count=products_count, 
                          resources_count=resources_count)

# 分类管理
@app.route('/admin/categories')
@admin_required
def admin_categories():
    categories = Category.query.all()
    return render_template('admin/categories.html', categories=categories)

# 添加分类
@app.route('/admin/categories/add', methods=['GET', 'POST'])
@admin_required
def add_category():
    if request.method == 'POST':
        name = request.form['name']
        if Category.query.filter_by(name=name).first():
            flash('该分类已存在', 'danger')
            return redirect(url_for('add_category'))
        
        new_category = Category(name=name)
        db.session.add(new_category)
        db.session.commit()
        flash('分类添加成功', 'success')
        return redirect(url_for('admin_categories'))
    
    return render_template('admin/add_category.html')

# 编辑分类
@app.route('/admin/categories/edit/<int:category_id>', methods=['GET', 'POST'])
@admin_required
def edit_category(category_id):
    category = Category.query.get_or_404(category_id)
    
    if request.method == 'POST':
        name = request.form['name']
        if Category.query.filter_by(name=name).first() and name != category.name:
            flash('该分类已存在', 'danger')
            return redirect(url_for('edit_category', category_id=category_id))
        
        category.name = name
        db.session.commit()
        flash('分类更新成功', 'success')
        return redirect(url_for('admin_categories'))
    
    return render_template('admin/edit_category.html', category=category)

# 删除分类
@app.route('/admin/categories/delete/<int:category_id>', methods=['POST'])
@admin_required
def delete_category(category_id):
    category = Category.query.get_or_404(category_id)
    
    # 检查是否有关联产品
    if Product.query.filter_by(category_id=category_id).first():
        flash('该分类下有关联产品，无法删除', 'danger')
        return redirect(url_for('admin_categories'))
        
    db.session.delete(category)
    db.session.commit()
    flash('分类删除成功', 'success')
    return redirect(url_for('admin_categories'))

# 产品管理
@app.route('/admin/products')
@admin_required
def admin_products():
    products = Product.query.all()
    return render_template('admin/products.html', products=products)

# 添加产品
@app.route('/admin/products/add', methods=['GET', 'POST'])
@admin_required
def add_product():
    categories = Category.query.all()
    if request.method == 'POST':
        name = request.form['name']
        model = request.form['model']
        description = request.form['description']
        category_id = request.form['category_id']
        
        # 处理图片上传
        image_file = request.files.get('image')
        image_filename = None
        
        if image_file and image_file.filename and allowed_file(image_file.filename):
            image_filename = secure_filename(image_file.filename)
            # 确保文件名唯一
            image_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{image_filename}"
            image_path = os.path.join(app.config['UPLOAD_FOLDER'], image_filename)
            image_file.save(image_path)
        
        new_product = Product(
            name=name,
            model=model,
            description=description,
            image_filename=image_filename,
            category_id=category_id
        )
        
        db.session.add(new_product)
        db.session.commit()
        flash('产品添加成功', 'success')
        return redirect(url_for('admin_products'))
        
    return render_template('admin/add_product.html', categories=categories)

# 编辑产品
@app.route('/admin/products/edit/<int:product_id>', methods=['GET', 'POST'])
@admin_required
def edit_product(product_id):
    product = Product.query.get_or_404(product_id)
    categories = Category.query.all()
    
    if request.method == 'POST':
        product.name = request.form['name']
        product.model = request.form['model']
        product.description = request.form['description']
        product.category_id = request.form['category_id']
        
        # 处理新图片上传
        image_file = request.files.get('image')
        if image_file and image_file.filename and allowed_file(image_file.filename):
            # 删除旧图片
            if product.image_filename:
                old_image_path = os.path.join(app.config['UPLOAD_FOLDER'], product.image_filename)
                if os.path.exists(old_image_path):
                    os.remove(old_image_path)
            
            # 保存新图片
            image_filename = secure_filename(image_file.filename)
            image_filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{image_filename}"
            image_path = os.path.join(app.config['UPLOAD_FOLDER'], image_filename)
            image_file.save(image_path)
            product.image_filename = image_filename
        
        db.session.commit()
        flash('产品更新成功', 'success')
        return redirect(url_for('admin_products'))
        
    return render_template('admin/edit_product.html', product=product, categories=categories)

# 删除产品
@app.route('/admin/products/delete/<int:product_id>', methods=['POST'])
@admin_required
def delete_product(product_id):
    product = Product.query.get_or_404(product_id)
    
    # 删除产品图片
    if product.image_filename:
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], product.image_filename)
        if os.path.exists(image_path):
            os.remove(image_path)
    
    # 删除关联资源
    resources = Resource.query.filter_by(product_id=product_id).all()
    for resource in resources:
        resource_path = os.path.join(app.config['UPLOAD_FOLDER'], resource.filename)
        if os.path.exists(resource_path):
            os.remove(resource_path)
        db.session.delete(resource)
    
    db.session.delete(product)
    db.session.commit()
    flash('产品删除成功', 'success')
    return redirect(url_for('admin_products'))

# 资源管理
@app.route('/admin/resources')
@admin_required
def admin_resources():
    resources = Resource.query.all()
    return render_template('admin/resources.html', resources=resources)

# 添加资源
@app.route('/admin/resources/add', methods=['GET', 'POST'])
@admin_required
def add_resource():
    products = Product.query.all()
    resource_types = Resource.allowed_types()
    
    if request.method == 'POST':
        name = request.form['name']
        product_id = request.form['product_id']
        resource_type = request.form['resource_type']
        
        # 验证资源类型是否有效
        if resource_type not in resource_types:
            flash('无效的资源类型', 'danger')
            return redirect(url_for('add_resource'))
        
        # 处理文件上传
        resource_file = request.files.get('resource_file')
        if not resource_file or not resource_file.filename:
            flash('请选择要上传的文件', 'danger')
            return redirect(url_for('add_resource'))
            
        if not allowed_file(resource_file.filename):
            flash('不支持的文件类型', 'danger')
            return redirect(url_for('add_resource'))
        
        filename = secure_filename(resource_file.filename)
        # 确保文件名唯一
        filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        resource_file.save(file_path)
        
        new_resource = Resource(
            name=name,
            filename=filename,
            resource_type=resource_type,
            product_id=product_id
        )
        
        db.session.add(new_resource)
        db.session.commit()
        flash('资源添加成功', 'success')
        return redirect(url_for('admin_resources'))
        
    return render_template('admin/add_resource.html', products=products, resource_types=resource_types)

# 编辑资源
@app.route('/admin/resources/edit/<int:resource_id>', methods=['GET', 'POST'])
@admin_required
def edit_resource(resource_id):
    resource = Resource.query.get_or_404(resource_id)
    products = Product.query.all()
    resource_types = Resource.allowed_types()
    
    if request.method == 'POST':
        name = request.form['name']
        product_id = request.form['product_id']
        resource_type = request.form['resource_type']
        
        # 验证资源类型是否有效
        if resource_type not in resource_types:
            flash('无效的资源类型', 'danger')
            return redirect(url_for('edit_resource', resource_id=resource_id))
        
        resource.name = name
        resource.product_id = product_id
        resource.resource_type = resource_type
        
        # 处理新文件上传（可选）
        resource_file = request.files.get('resource_file')
        if resource_file and resource_file.filename and allowed_file(resource_file.filename):
            # 删除旧文件
            old_file_path = os.path.join(app.config['UPLOAD_FOLDER'], resource.filename)
            if os.path.exists(old_file_path):
                os.remove(old_file_path)
            
            # 保存新文件
            filename = secure_filename(resource_file.filename)
            filename = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            resource_file.save(file_path)
            resource.filename = filename
        
        db.session.commit()
        flash('资源更新成功', 'success')
        return redirect(url_for('admin_resources'))
        
    return render_template('admin/edit_resource.html', 
                          resource=resource, 
                          products=products,
                          resource_types=resource_types)

# 删除资源
@app.route('/admin/resources/delete/<int:resource_id>', methods=['POST'])
@admin_required
def delete_resource(resource_id):
    resource = Resource.query.get_or_404(resource_id)
    
    # 删除文件
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], resource.filename)
    if os.path.exists(file_path):
        os.remove(file_path)
    
    db.session.delete(resource)
    db.session.commit()
    flash('资源删除成功', 'success')
    return redirect(url_for('admin_resources'))

# 初始化数据库
with app.app_context():
    db.create_all()
    # 检查是否有管理员，如果没有则创建默认管理员
    if not Admin.query.first():
        admin = Admin(username='admin', password='admin123')  # 实际应用中应使用哈希密码
        db.session.add(admin)
        db.session.commit()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
