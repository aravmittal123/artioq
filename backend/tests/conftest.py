import os
if os.environ.get('ARTIOQ_POSTGRES_TESTS') != '1':
    os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['APP_SECRET_KEY'] = 'test-secret-only'
