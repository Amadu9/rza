from flask import Flask, url_for, redirect, request, render_template, session, jsonify, flash
from flask_login import LoginManager, login_user, logout_user, login_required, UserMixin, current_user

from  flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

import sqlite3
import stripe 
import os 

from datetime import datetime

from dotenv import load_dotenv

from flask_mail import Mail, Message




HOTEL_PRICES= {
    "Standard" : 100,
    "Family" : 180,
    "Safari View" : 300
}

ZOO_TICKET_PRICE = 25

app=Flask(__name__)

load_dotenv()
app.secret_key= '\x85g\x1c\x19#[\x13\xb0\xf2VtK\xac\x8b\xac\xc2'
stripe.api_key= os.getenv("STRIPE_SECRET_KEY")

YOUR_DOMAIN = "http://127.0.0.1:5000"

def get_db():
    return sqlite3.connect("rsa.db")

#create payment db+tables

app.config.update(
    MAIL_SERVER="smtp.gmail.com",
    MAIL_PORT=587,
    MAIL_USE_TLS= True,
    MAIL_USERNAME= "adebolaruth736@gmail.com",
    MAIL_PASSWORD= "MAIL_PASSWORD",
    MAIL_DEFAULT_SENDER= ("RZA", "info@rza.com")
)

mail=Mail(app)

def get_dbp():
    conn= sqlite3.connect("payments.db")

    conn.row_factory=sqlite3.Row
    return conn

def init_db():
    db=get_dbp()
    db.execute(
        """CREATE TABLE IF NOT EXISTS payments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        amount INTEGER,
        status TEXT,
        stripe_id TEXT)"""
    )
    db.commit()
#init_db()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method=="POST":
        hashed_pw= generate_password_hash(request.form["password"])
        db= get_db()
        db.execute(
            "   INSERT INTO user (name, email, password) VALUES(?, ?, ?)",
            (request.form["name"], request.form["email"], hashed_pw)
        )
        db.commit()
        return redirect ("/login")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method=="POST":
        db=get_db()
        user=db.execute(
            "SELECT * FROM user WHERE email= ?",
            (request.form["email"],)). fetchone()
        if user and check_password_hash(user[3], request.form["password"]):
            session["user_id"]= user[0]
            return redirect ("/dashboard")
    return render_template("login.html")

@app.route("/hotel_booking", methods=["GET", "POST"])
def hotel_booking():
    if "user_id" not in session:
        return redirect("/login")
    
    total_price=None

    if request.method == "POST":
        check_in = request.form["check_in"]
        check_out = request.form["check_out"]
        room_type = request.form["room"]

        d1= datetime.strptime(check_in, "%Y-%m-%d")
        d2= datetime.strptime(check_out, "%Y-%m-%d")
        nights= (d2 - d1).days
        
        if nights <= 0:
            return render_template("hotel_booking.html", error="Invalid date")
        
        price_per_night =  HOTEL_PRICES.get(room_type, 0)
        total_price = nights*price_per_night


        db=get_db()
        user=db.execute(
            "INSERT INTO hotel_booking (user_id, check_in, check_out, room_type) VALUES(?, ?, ?, ?)",
            (session["user_id"], request.form["check_in"], request.form["check_out"], request.form["room"])
        )
        db.execute(
            "UPDATE user SET loyalty_point=loyalty_point+10 WHERE id=?", (session["user_id"],)
        )

        db.commit()

        return render_template(
            "hotel_booking.html",
            total_price=total_price,
            nights=nights,
            room_type=room_type,
            check_in=check_in,
            check_out=check_out,
            stripe_amount= total_price,
            description= f"Hotel Booking ({room_type} room for {nights} night)"
        )
        
    return render_template("hotel_booking.html")

@app.route("/zoo_booking", methods=["GET", "POST"])
def zoo_booking():
    total_price = None
    if request.method=="POST":
        tickets= int(request.form["tickets"])
        visit_date = request.form["date"]

        total_price_price= tickets * ZOO_TICKET_PRICE


        db=get_db()
        user=db.execute(
            "INSERT INTO zoo_bookings (user_id, visit_date, tickets) VALUES(?, ?, ?)",
            (session["user_id"], visit_date, tickets, total_price)
        )

        db.execute(
            "UPDATE user SET loyalty_point=loyalty_point+10 WHERE id=?", (session["user_id"],)
        )
        db.commit()
    
        return render_template(
            "zoo_booking.html",
            total_price=total_price,
            stripe_amount=total_price,
            description= "zoo tickets ({tickets} tickets)"
            )

    return render_template("zoo_booking.html", total_price=total_price)


@app.route("/create-checkout-session", methods=["POST"])
def create_checkout_session():
    data= request.get_json()

    if not data:
        return jsonify({"error":"No data received"}), 400
    
    amount = int(data["amount"])
    description = data["description"]

    try:
        checkout_session = stripe.checkout.Session.create(
            payment_method_types= ["card"],
            line_items=[{
                "price_data": {
                    "currency":"usd",
                    "product_data": {
                        "name": description,
                    },
                    "unit_amount" : amount*100 #cents
                },
                "quantity" : 1,
            }],
            mode="payment",
            success_url= YOUR_DOMAIN + "/payment-sucess",
            cancel_url= YOUR_DOMAIN + "/payment-cancel",
        )

        #save payment
        db = get_dbp()
        db.execute(
            "INSERT INTO payments (amount, status, stripe_id) VALUES(?, ?, ?)",
            (amount, "created", checkout_session.id)
        )
        db.commit()
 
        return jsonify({"id": checkout_session.id})
   
    except Exception as e:
        print("Stripe error:", e)
        return jsonify({"error": str(e)}), 403
    

@app.route("/payment-success")
def payment_success():
    return render_template("payment_success.html")

@app.route("/payment-cancel")
def payment_cancel():
    return render_template("payment_cancel.html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect ("/login")
    
    db= get_db()
    user= db.execute(
        "SELECT * FROM user WHERE id=?", 
        (session["user_id"],)
    ).fetchone()
    return render_template("dashboard.html", user=user)


@app.route("/educational_visit", methods=["GET", "POST"])
def educational_visit():
    if request.method== "POST":
        #get form data
        school_name= request.form["school_name"]
        contact_name= request.form["contact_name"]
        email= request.form["email"]
        visit_date= request.form["visit_date"]
        students= request.form["students"]
        level= request.form["level"]
        message= request.form["message"]


        try: 
            msg=Message(
                subject="Your educational visit to RZA",
                recipients=(email)
            )
            msg.body= f"""Hello {contact_name},
            thank you for your booking
            Here are your visit details:
            
            School/Organisation: {school_name}
            Visit date: {visit_date}
            Number of students: {students}
            Educational Level: {level}
            Additional notes: {message if message else None}

            We look forward to welcoming you and your students!

            Best Regards, 
            RZA
            """
            mail.send(msg)
            flash("Your visit requests is accepted, an email is sent to you.", "success")
        except Exception as e:
            print("error send email", e)
            flash("Visit accepted but email not sent", "warning")


        print(school_name, contact_name, email, visit_date, students, level, message)

        flash("Educational visit request submitted successfully!", "success")
        return redirect(url_for("educational_visit"))
    
    return render_template("educational_visit.html")

@app.route("/view_resources")
def view_resources():
    return render_template("view_resources.html")

if __name__ == "__main__":
    init_db()
    app.run(debug=True)