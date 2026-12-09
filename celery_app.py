from flask import Flask
from tasks import celery
from config import config
from utils.file_cleaner import FileCleaner

def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    file_cleaner = FileCleaner(app)
    file_cleaner.start()
    
    return app, celery, file_cleaner
