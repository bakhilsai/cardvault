from flask import Flask, request, redirect, url_for, flash, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_bcrypt import Bcrypt
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)

# --- Configuration ---
# In a production environment, use environment variables for sensitive data.
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'a_more_secure_default_secret_key')
db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'database', 'cards.db')
upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{db_path}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = upload_folder


# --- Extensions ---
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# --- Models ---
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    cards = db.relationship('Card', backref='owner', lazy=True)

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

class Card(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    website = db.Column(db.String(120))
    category = db.Column(db.String(50))
    front_image_path = db.Column(db.String(200))
    back_image_path = db.Column(db.String(200))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)


# --- Template Routes ---
@app.route('/')
@login_required
def index():
    search_query = request.args.get('search', '')
    category_filter = request.args.get('category', '')

    query = Card.query.filter_by(owner=current_user)

    if search_query:
        query = query.filter(Card.name.ilike(f'%{search_query}%'))

    if category_filter:
        query = query.filter(Card.category.ilike(f'%{category_filter}%'))

    cards = query.all()

    return render_template('index.html', cards=cards)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash('Username already exists.', 'error')
            return redirect(url_for('register'))

        new_user = User(username=username)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password', 'error')
            return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/add_card', methods=['POST'])
@login_required
def add_card():
    data = request.form
    front_image = request.files.get('front_image')
    back_image = request.files.get('back_image')

    def save_image(image_file):
        if image_file and image_file.filename != '':
            filename = secure_filename(image_file.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            image_file.save(save_path)
            return os.path.join('uploads', filename)
        return None

    front_image_path = save_image(front_image)
    back_image_path = save_image(back_image)

    new_card = Card(
        name=data['name'],
        phone=data.get('phone'),
        email=data.get('email'),
        website=data.get('website'),
        category=data.get('category'),
        front_image_path=front_image_path,
        back_image_path=back_image_path,
        owner=current_user
    )
    db.session.add(new_card)
    db.session.commit()
    flash('Card added successfully!', 'success')
    return redirect(url_for('index'))

@app.route('/delete_card/<int:card_id>')
@login_required
def delete_card(card_id):
    card = Card.query.get_or_404(card_id)
    if card.owner != current_user:
        flash('You do not have permission to delete this card.', 'error')
        return redirect(url_for('index'))
    db.session.delete(card)
    db.session.commit()
    flash('Card deleted successfully!', 'success')
    return redirect(url_for('index'))

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    from flask import send_from_directory
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# --- API Routes ---
@app.route('/api/cards', methods=['GET'])
@login_required
def get_cards():
    cards = Card.query.filter_by(owner=current_user).all()
    return jsonify([{
        'id': card.id, 'name': card.name, 'phone': card.phone, 'email': card.email,
        'website': card.website, 'category': card.category,
        'front_image_path': card.front_image_path, 'back_image_path': card.back_image_path
    } for card in cards])

@app.route('/api/cards/<int:card_id>', methods=['GET'])
@login_required
def get_card(card_id):
    card = Card.query.get_or_404(card_id)
    if card.owner != current_user:
        return jsonify({'error': 'Permission denied'}), 403
    return jsonify({
        'id': card.id, 'name': card.name, 'phone': card.phone, 'email': card.email,
        'website': card.website, 'category': card.category,
        'front_image_path': card.front_image_path, 'back_image_path': card.back_image_path
    })

@app.route('/api/cards', methods=['POST'])
@login_required
def create_card():
    # Note: This API endpoint does not handle file uploads.
    # It's designed for JSON-based clients.
    data = request.get_json()
    if not data or 'name' not in data:
        return jsonify({'error': 'Missing data'}), 400

    new_card = Card(
        name=data['name'],
        phone=data.get('phone'),
        email=data.get('email'),
        website=data.get('website'),
        category=data.get('category'),
        owner=current_user
    )
    db.session.add(new_card)
    db.session.commit()
    return jsonify({'message': 'Card created', 'id': new_card.id}), 201

@app.route('/api/cards/<int:card_id>', methods=['PUT'])
@login_required
def update_card(card_id):
    card = Card.query.get_or_404(card_id)
    if card.owner != current_user:
        return jsonify({'error': 'Permission denied'}), 403

    data = request.get_json()
    card.name = data.get('name', card.name)
    card.phone = data.get('phone', card.phone)
    card.email = data.get('email', card.email)
    card.website = data.get('website', card.website)
    card.category = data.get('category', card.category)
    db.session.commit()
    return jsonify({'message': 'Card updated'})

@app.route('/api/cards/<int:card_id>', methods=['DELETE'])
@login_required
def api_delete_card(card_id):
    card = Card.query.get_or_404(card_id)
    if card.owner != current_user:
        return jsonify({'error': 'Permission denied'}), 403
    db.session.delete(card)
    db.session.commit()
    return jsonify({'message': 'Card deleted'})


# --- Main Execution ---
if __name__ == '__main__':
    with app.app_context():
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        db.create_all()
    app.run(debug=True, use_reloader=False)