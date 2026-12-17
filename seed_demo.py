"""Create the demo account for the presentation:  python seed_demo.py"""
from flashcards_app import create_app, demo

app = create_app()
with app.app_context():
    if demo.seed() is None:
        print("The demo account already exists. Log in with  demo / demo12345")
    else:
        print("Demo account created. Log in with  demo / demo12345")
