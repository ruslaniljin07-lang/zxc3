from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    xp = db.Column(db.Integer, default=0)
    level = db.Column(db.Integer, default=0)
    streak_count = db.Column(db.Integer, default=0)
    last_login = db.Column(db.DateTime, default=datetime.now)
    current_language = db.Column(db.String(20), default='python')
    # день последней активности — по нему считается серия «дней подряд»
    last_active = db.Column(db.Date, nullable=True)

class LanguageProgress(db.Model):
    __tablename__ = 'language_progress'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    language = db.Column(db.String(20), nullable=False)
    xp = db.Column(db.Integer, default=0)
    level = db.Column(db.Integer, default=0)
    started_at = db.Column(db.DateTime, default=datetime.now)
    completed = db.Column(db.Boolean, default=False)
    user = db.relationship('User', backref='language_progress')

class TestResult(db.Model):
    __tablename__ = 'test_results'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    language = db.Column(db.String(20), nullable=False)
    score = db.Column(db.Integer, default=0)
    level = db.Column(db.Integer, default=0)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    # 'entrance' — входной тест, 'module' — тест модуля
    # ('' — записи, сделанные до появления этой колонки)
    kind = db.Column(db.String(20), default='entrance')
    module_id = db.Column(db.Integer, default=0)
    total = db.Column(db.Integer, default=0)

class LessonProgress(db.Model):
    __tablename__ = 'lesson_progress'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    language = db.Column(db.String(20), nullable=False)
    lesson_id = db.Column(db.Integer, nullable=False)
    module_id = db.Column(db.Integer, nullable=False)
    completed = db.Column(db.Boolean, default=False)
    attempts = db.Column(db.Integer, default=0)
    best_code = db.Column(db.Text, default='')

class TaskProgress(db.Model):
    __tablename__ = 'task_progress'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    language = db.Column(db.String(20), nullable=False)
    lesson_id = db.Column(db.Integer, nullable=False, default=0)
    task_id = db.Column(db.Integer, nullable=False)
    completed = db.Column(db.Boolean, default=False)
    code = db.Column(db.Text, default='')
    attempts = db.Column(db.Integer, default=0)

class StreakReward(db.Model):
    __tablename__ = 'streak_rewards'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    days = db.Column(db.Integer, nullable=False)
    reward_type = db.Column(db.String(50))
    reward_value = db.Column(db.Integer)
    date_earned = db.Column(db.DateTime, default=datetime.now)
    user = db.relationship('User', backref='streak_rewards', lazy=True)

class Achievement(db.Model):
    __tablename__ = 'achievements'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    icon = db.Column(db.String(10))
    xp_reward = db.Column(db.Integer, default=10)
    condition_type = db.Column(db.String(50))
    condition_value = db.Column(db.Integer)
    language = db.Column(db.String(20), default='all')

class UserAchievement(db.Model):
    __tablename__ = 'user_achievements'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    achievement_id = db.Column(db.Integer, db.ForeignKey('achievements.id'), nullable=False)
    date_earned = db.Column(db.DateTime, default=datetime.now)
    user = db.relationship('User', backref='user_achievements', lazy=True)

class LeaderboardEntry(db.Model):
    __tablename__ = 'leaderboard'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    language = db.Column(db.String(20), nullable=False)
    rank = db.Column(db.Integer)
    xp = db.Column(db.Integer)
    last_updated = db.Column(db.DateTime, default=datetime.now)
    user = db.relationship('User', backref='leaderboard_entries', lazy='joined')


class AiHintLog(db.Model):
    """Журнал обращений к ИИ-наставнику: лимиты, расходы и аналитика."""
    __tablename__ = 'ai_hint_log'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False,
                        index=True)
    language = db.Column(db.String(20), nullable=False)
    kind = db.Column(db.String(20), nullable=False)       # task | lesson
    item_id = db.Column(db.Integer, nullable=False)
    task_num = db.Column(db.Integer, default=1)
    # ok | cached | leak_blocked | refusal | error | not_configured
    status = db.Column(db.String(20), nullable=False)
    model = db.Column(db.String(60), default='')
    input_tokens = db.Column(db.Integer, default=0)
    output_tokens = db.Column(db.Integer, default=0)
    latency_ms = db.Column(db.Integer, default=0)
    request_id = db.Column(db.String(80), default='')
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)
