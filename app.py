import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///dinein.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Models
class Meal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    hall = db.Column(db.String(100), default="Main Dining Hall")
    image_url = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    meal_id = db.Column(db.Integer, db.ForeignKey('meal.id'), nullable=False)
    username = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    meal = db.relationship('Meal', backref='reviews')

class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey('review.id'), nullable=False)
    username = db.Column(db.String(100), nullable=False)
    __table_args__ = (db.UniqueConstraint('review_id', 'username'),)
    review = db.relationship('Review', backref='likes')

class Follow(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    follower = db.Column(db.String(100), nullable=False)
    followee = db.Column(db.String(100), nullable=False)
    __table_args__ = (db.UniqueConstraint('follower', 'followee'),)

# Seed data
def seed_database():
    if Meal.query.first():
        return
    
    meals = [
        Meal(name="Mystery Meat Monday Special", hall="Elior Campus Kitchen"),
        Meal(name="Sodexo Global Bowl", hall="Quad Hall"),
        Meal(name="Chartwells Vegan Burrito", hall="Student Center"),
        Meal(name="UMass Amherst Tofu Stir-Fry", hall="Hampshire Dining Commons"),
        Meal(name="Late Night Pizza at the HUB", hall="The HUB"),
    ]
    db.session.add_all(meals)
    db.session.commit()

    reviews = [
        Review(meal_id=1, username="student_vet", rating=2, comment="Tasted like regret and a little bit of cardboard."),
        Review(meal_id=1, username="freshman15", rating=1, comment="I think this was the same meat from last week's meatloaf."),
        Review(meal_id=2, username="spice_king", rating=4, comment="Actually decent bowl! The sriracha helped."),
        Review(meal_id=3, username="green_eater", rating=5, comment="Chartwells finally did something right. Loved it."),
        Review(meal_id=4, username="mass_attacks", rating=3, comment="UMass is always solid but this was just okay."),
        Review(meal_id=5, username="night_owl", rating=5, comment="Late night pizza saved my GPA."),
    ]
    db.session.add_all(reviews)
    db.session.commit()

    likes = [
        Like(review_id=1, username="food_critic"),
        Like(review_id=2, username="food_critic"),
        Like(review_id=3, username="mass_attacks"),
        Like(review_id=5, username="freshman15"),
    ]
    db.session.add_all(likes)
    db.session.commit()

with app.app_context():
    db.create_all()
    seed_database()

# Helpers
def get_badges(review_count):
    badges = []
    if review_count >= 20:
        badges.append("Gourmet Guru")
    if review_count >= 10:
        badges.append("The Critic")
    if review_count >= 5:
        badges.append("Iron Stomach")
    return badges

def get_leaderboard():
    return db.session.query(Review.username, func.count(Review.id).label('count')).group_by(Review.username).order_by(func.count(Review.id).desc()).limit(10).all()

def get_trending_meals():
    # meals with most reviews in last 7 days
    week_ago = datetime.utcnow()
    trending = db.session.query(Meal, func.count(Review.id).label('count')).join(Review).filter(Review.created_at >= week_ago).group_by(Meal).order_by(func.count(Review.id).desc()).limit(5).all()
    return [m[0] for m in trending]

# Routes
@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # Handle new review
        meal_id = request.form.get('meal_id')
        rating = request.form.get('rating')
        comment = request.form.get('comment')
        username = session.get('username', 'anonymous')
        if not meal_id or not rating:
            flash("Meal and rating required.")
            return redirect(url_for('index'))
        try:
            meal_id = int(meal_id)
            rating = int(rating)
        except ValueError:
            flash("Invalid input.")
            return redirect(url_for('index'))
        review = Review(meal_id=meal_id, username=username, rating=rating, comment=comment)
        db.session.add(review)
        db.session.commit()
        flash("Your review has been posted!")
        return redirect(url_for('index'))
    
    username = session.get('username', None)
    # get all reviews with associated meals
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    meals = Meal.query.all()
    leaderboard = get_leaderboard()
    trending_meals = get_trending_meals()
    badges = get_badges(Review.query.filter_by(username=username).count()) if username else []
    return render_template('index.html', reviews=reviews, meals=meals, username=username, leaderboard=leaderboard, trending_meals=trending_meals, badges=badges)

@app.route('/set_username', methods=['POST'])
def set_username():
    username = request.form.get('username', '').strip()
    if username:
        session['username'] = username
        flash(f"Welcome, {username}!")
    return redirect(url_for('index'))

@app.route('/profile/<username>')
def profile(username):
    user_reviews = Review.query.filter_by(username=username).order_by(Review.created_at.desc()).all()
    review_count = len(user_reviews)
    badges = get_badges(review_count)
    followers_count = Follow.query.filter_by(followee=username).count()
    following_count = Follow.query.filter_by(follower=username).count()
    is_following = Follow.query.filter_by(follower=session.get('username'), followee=username).first() is not None if session.get('username') else False
    return render_template('profile.html', username=username, reviews=user_reviews, badges=badges, followers_count=followers_count, following_count=following_count, is_following=is_following)

@app.route('/meal/<int:meal_id>')
def meal_detail(meal_id):
    meal = Meal.query.get_or_404(meal_id)
    reviews = Review.query.filter_by(meal_id=meal_id).order_by(Review.created_at.desc()).all()
    avg_rating = db.session.query(func.avg(Review.rating)).filter_by(meal_id=meal_id).scalar() or 0
    return render_template('meal.html', meal=meal, reviews=reviews, avg_rating=round(avg_rating, 1))

@app.route('/like/<int:review_id>', methods=['POST'])
def like_review(review_id):
    username = session.get('username', 'anonymous')
    existing = Like.query.filter_by(review_id=review_id, username=username).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        flash("Unliked.")
    else:
        like = Like(review_id=review_id, username=username)
        db.session.add(like)
        db.session.commit()
        flash("Liked!")
    return redirect(request.referrer or url_for('index'))

@app.route('/follow/<username>', methods=['POST'])
def follow_user(username):
    follower = session.get('username')
    if not follower:
        flash("Set your username first.")
        return redirect(url_for('index'))
    if follower == username:
        flash("You cannot follow yourself.")
        return redirect(request.referrer or url_for('index'))
    existing = Follow.query.filter_by(follower=follower, followee=username).first()
    if existing:
        db.session.delete(existing)
        flash(f"Unfollowed {username}.")
    else:
        follow = Follow(follower=follower, followee=username)
        db.session.add(follow)
        flash(f"Now following {username}.")
    db.session.commit()
    return redirect(request.referrer or url_for('profile', username=username))

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
# nudge
# nudge
