from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from datetime import datetime, timedelta
import json
import numpy as np
from werkzeug.security import generate_password_hash, check_password_hash
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'smartsoil_ai_hackathon_2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///smartsoil.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
migrate = Migrate(app, db)

# Models
class Farmer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), unique=True, nullable=False)
    fpo_id = db.Column(db.Integer, db.ForeignKey('fpo.id'), nullable=False)
    farm_size_acres = db.Column(db.Float, nullable=False)
    agro_climatic_zone = db.Column(db.String(50), nullable=False)
    micro_zone = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    soil_tests = db.relationship('SoilTest', backref='farmer', lazy=True)
    recommendations = db.relationship('Recommendation', backref='farmer', lazy=True)
    adoption_records = db.relationship('AdoptionRecord', backref='farmer', lazy=True)

class FPO(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    contact_person = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class SoilTest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey('farmer.id'), nullable=False)
    test_date = db.Column(db.DateTime, default=datetime.utcnow)
    soc_percentage = db.Column(db.Float, nullable=False)
    nitrogen = db.Column(db.Float)
    phosphorus = db.Column(db.Float)
    potassium = db.Column(db.Float)
    ph_level = db.Column(db.Float)
    organic_matter = db.Column(db.Float)
    test_type = db.Column(db.String(20), default='baseline')  # baseline, seasonal

class Crop(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    growing_season_days = db.Column(db.Integer)
    water_requirement = db.Column(db.Float)
    nitrogen_requirement = db.Column(db.Float)
    carbon_sequestration_potential = db.Column(db.Float)

class Recommendation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey('farmer.id'), nullable=False)
    season = db.Column(db.String(20), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    crop_id = db.Column(db.Integer, db.ForeignKey('crop.id'), nullable=False)
    
    # Fertilizer recommendations
    nitrogen_dosage = db.Column(db.Float)
    phosphorus_dosage = db.Column(db.Float)
    potassium_dosage = db.Column(db.Float)
    
    # Practice recommendations
    crop_rotation_recommended = db.Column(db.Boolean, default=False)
    residue_incorporation = db.Column(db.Boolean, default=False)
    organic_substitution_percentage = db.Column(db.Float, default=0)
    
    # Predictions
    predicted_yield = db.Column(db.Float)
    predicted_soc_change = db.Column(db.Float)
    predicted_profit_change = db.Column(db.Float)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='active')  # active, income_protection

class AdoptionRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey('farmer.id'), nullable=False)
    recommendation_id = db.Column(db.Integer, db.ForeignKey('recommendation.id'), nullable=False)
    
    # Actual practices implemented
    fertilizer_adherence_percentage = db.Column(db.Float)  # % of recommended dosage
    crop_rotation_implemented = db.Column(db.Boolean, default=False)
    residue_incorporated = db.Column(db.Boolean, default=False)
    organic_substitution_actual = db.Column(db.Float)
    
    # Actual results
    actual_yield = db.Column(db.Float)
    actual_cost = db.Column(db.Float)
    actual_profit = db.Column(db.Float)
    
    verification_method = db.Column(db.String(50))  # photo, voice, fpo_audit
    verified_by = db.Column(db.String(100))
    verification_date = db.Column(db.DateTime)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# AI Recommendation Engine
class SmartSoilAI:
    def __init__(self):
        self.target_soc_increase = 0.2  # 0.2% over 3 seasons
        self.profit_tolerance = 5.0  # ±5% profit tolerance
        self.max_advisory_cost = 8.0  # USD per acre per year
        self.climate_safeguard_threshold = 7.0  # 7% yield loss threshold
        
    def generate_recommendations(self, farmer, current_soc, season, year):
        """Generate personalized recommendations for farmer"""
        
        # Get baseline data
        baseline_soil = SoilTest.query.filter_by(
            farmer_id=farmer.id, 
            test_type='baseline'
        ).first()
        
        if not baseline_soil:
            return None
            
        # Calculate required SOC improvement per season
        required_seasonal_soc_increase = self.target_soc_increase / 3
        
        # Check climate conditions (simplified - in real app would use weather API)
        climate_risk = self.assess_climate_risk(farmer.agro_climatic_zone, season)
        
        if climate_risk > self.climate_safeguard_threshold:
            return self.generate_income_protection_recommendation(farmer, season, year)
        
        # Generate standard SOC improvement recommendations
        recommendations = {
            'nitrogen_dosage': self.calculate_optimal_nitrogen(baseline_soil, current_soc),
            'phosphorus_dosage': self.calculate_optimal_phosphorus(baseline_soil),
            'potassium_dosage': self.calculate_optimal_potassium(baseline_soil),
            'crop_rotation_recommended': True,
            'residue_incorporation': True,
            'organic_substitution_percentage': 15.0,  # Start with 15% organic substitution
            'predicted_yield': self.predict_yield(farmer, baseline_soil),
            'predicted_soc_change': required_seasonal_soc_increase,
            'predicted_profit_change': 2.0,  # Target 2% profit increase
            'status': 'active'
        }
        
        return recommendations
    
    def assess_climate_risk(self, zone, season):
        """Simplified climate risk assessment"""
        # In real implementation, would use weather data, satellite imagery
        risk_factors = {
            'monsoon': 3.0,
            'summer': 5.0,
            'winter': 1.0
        }
        return risk_factors.get(season, 2.0)
    
    def generate_income_protection_recommendation(self, farmer, season, year):
        """Generate recommendations focused on income protection during climate stress"""
        return {
            'nitrogen_dosage': 40.0,  # Conservative dosage
            'phosphorus_dosage': 20.0,
            'potassium_dosage': 20.0,
            'crop_rotation_recommended': False,  # Focus on stability
            'residue_incorporation': True,
            'organic_substitution_percentage': 5.0,  # Minimal organic substitution
            'predicted_yield': self.predict_yield(farmer, None) * 0.93,  # 7% loss expected
            'predicted_soc_change': 0.05,  # Minimal SOC focus
            'predicted_profit_change': -2.0,  # Accept small loss for stability
            'status': 'income_protection'
        }
    
    def calculate_optimal_nitrogen(self, soil_test, current_soc):
        """Calculate optimal nitrogen dosage based on soil test and SOC"""
        base_nitrogen = 50.0  # kg per acre base
        soc_factor = (2.0 - current_soc) * 10  # More nitrogen for lower SOC
        return max(30.0, min(80.0, base_nitrogen + soc_factor))
    
    def calculate_optimal_phosphorus(self, soil_test):
        """Calculate optimal phosphorus dosage"""
        if soil_test.phosphorus:
            if soil_test.phosphorus < 20:
                return 30.0
            elif soil_test.phosphorus < 40:
                return 25.0
            else:
                return 20.0
        return 25.0
    
    def calculate_optimal_potassium(self, soil_test):
        """Calculate optimal potassium dosage"""
        if soil_test.potassium:
            if soil_test.potassium < 150:
                return 25.0
            elif soil_test.potassium < 250:
                return 20.0
            else:
                return 15.0
        return 20.0
    
    def predict_yield(self, farmer, soil_test):
        """Simplified yield prediction"""
        base_yield = 2.5  # tons per acre
        if soil_test:
            soc_bonus = soil_test.soc_percentage * 0.5
            return base_yield + soc_bonus
        return base_yield

# Initialize AI Engine
ai_engine = SmartSoilAI()

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    farmers = Farmer.query.all()
    total_farmers = len(farmers)
    
    # Calculate metrics
    avg_soc = db.session.query(db.func.avg(SoilTest.soc_percentage)).scalar() or 0
    total_recommendations = Recommendation.query.count()
    active_recommendations = Recommendation.query.filter_by(status='active').count()
    
    return render_template('dashboard.html', 
                         total_farmers=total_farmers,
                         avg_soc=avg_soc,
                         total_recommendations=total_recommendations,
                         active_recommendations=active_recommendations)

@app.route('/farmers')
def farmers_list():
    farmers = Farmer.query.all()
    return render_template('farmers.html', farmers=farmers)

@app.route('/farmer/<int:farmer_id>')
def farmer_detail(farmer_id):
    farmer = Farmer.query.get_or_404(farmer_id)
    soil_tests = SoilTest.query.filter_by(farmer_id=farmer_id).order_by(SoilTest.test_date.desc()).all()
    recommendations = Recommendation.query.filter_by(farmer_id=farmer_id).order_by(Recommendation.created_at.desc()).all()
    adoption_records = AdoptionRecord.query.filter_by(farmer_id=farmer_id).all()
    
    return render_template('farmer_detail.html', 
                         farmer=farmer,
                         soil_tests=soil_tests,
                         recommendations=recommendations,
                         adoption_records=adoption_records)

@app.route('/add_farmer', methods=['GET', 'POST'])
def add_farmer():
    if request.method == 'POST':
        new_farmer = Farmer(
            name=request.form['name'],
            phone=request.form['phone'],
            fpo_id=request.form['fpo_id'],
            farm_size_acres=float(request.form['farm_size_acres']),
            agro_climatic_zone=request.form['agro_climatic_zone'],
            micro_zone=request.form['micro_zone']
        )
        db.session.add(new_farmer)
        db.session.commit()
        flash('Farmer added successfully!')
        return redirect(url_for('farmers_list'))
    
    fpos = FPO.query.all()
    return render_template('add_farmer.html', fpos=fpos)

@app.route('/soil_test/<int:farmer_id>', methods=['GET', 'POST'])
def add_soil_test(farmer_id):
    farmer = Farmer.query.get_or_404(farmer_id)
    
    if request.method == 'POST':
        soil_test = SoilTest(
            farmer_id=farmer_id,
            soc_percentage=float(request.form['soc_percentage']),
            nitrogen=float(request.form['nitrogen']) if request.form.get('nitrogen') else None,
            phosphorus=float(request.form['phosphorus']) if request.form.get('phosphorus') else None,
            potassium=float(request.form['potassium']) if request.form.get('potassium') else None,
            ph_level=float(request.form['ph_level']) if request.form.get('ph_level') else None,
            organic_matter=float(request.form['organic_matter']) if request.form.get('organic_matter') else None,
            test_type=request.form.get('test_type', 'seasonal')
        )
        db.session.add(soil_test)
        db.session.commit()
        flash('Soil test data added successfully!')
        return redirect(url_for('farmer_detail', farmer_id=farmer_id))
    
    return render_template('soil_test.html', farmer=farmer)

@app.route('/generate_recommendation/<int:farmer_id>', methods=['GET', 'POST'])
def generate_recommendation(farmer_id):
    farmer = Farmer.query.get_or_404(farmer_id)
    
    if request.method == 'POST':
        # Get latest soil test
        latest_soil_test = SoilTest.query.filter_by(farmer_id=farmer_id).order_by(SoilTest.test_date.desc()).first()
        
        if not latest_soil_test:
            flash('No soil test data available. Please add soil test first.')
            return redirect(url_for('farmer_detail', farmer_id=farmer_id))
        
        # Generate AI recommendations
        season = request.form['season']
        year = int(request.form['year'])
        crop_id = int(request.form['crop_id'])
        
        ai_recommendations = ai_engine.generate_recommendations(
            farmer, latest_soil_test.soc_percentage, season, year
        )
        
        if ai_recommendations:
            recommendation = Recommendation(
                farmer_id=farmer_id,
                season=season,
                year=year,
                crop_id=crop_id,
                **ai_recommendations
            )
            db.session.add(recommendation)
            db.session.commit()
            flash('AI recommendations generated successfully!')
        else:
            flash('Failed to generate recommendations. Please check farmer data.')
        
        return redirect(url_for('farmer_detail', farmer_id=farmer_id))
    
    crops = Crop.query.all()
    return render_template('generate_recommendation.html', farmer=farmer, crops=crops)

@app.route('/api/farmers')
def api_farmers():
    farmers = Farmer.query.all()
    return jsonify([{
        'id': f.id,
        'name': f.name,
        'phone': f.phone,
        'farm_size_acres': f.farm_size_acres,
        'agro_climatic_zone': f.agro_climatic_zone
    } for f in farmers])

@app.route('/api/recommendations/<int:farmer_id>')
def api_recommendations(farmer_id):
    recommendations = Recommendation.query.filter_by(farmer_id=farmer_id).order_by(Recommendation.created_at.desc()).all()
    return jsonify([{
        'id': r.id,
        'season': r.season,
        'year': r.year,
        'nitrogen_dosage': r.nitrogen_dosage,
        'phosphorus_dosage': r.phosphorus_dosage,
        'potassium_dosage': r.potassium_dosage,
        'crop_rotation_recommended': r.crop_rotation_recommended,
        'residue_incorporation': r.residue_incorporation,
        'organic_substitution_percentage': r.organic_substitution_percentage,
        'predicted_yield': r.predicted_yield,
        'predicted_soc_change': r.predicted_soc_change,
        'status': r.status
    } for r in recommendations])

@app.route('/api/adoption_record', methods=['POST'])
def api_adoption_record():
    data = request.get_json()
    
    adoption_record = AdoptionRecord(
        farmer_id=data['farmer_id'],
        recommendation_id=data['recommendation_id'],
        fertilizer_adherence_percentage=data['fertilizer_adherence_percentage'],
        crop_rotation_implemented=data['crop_rotation_implemented'],
        residue_incorporated=data['residue_incorporated'],
        organic_substitution_actual=data['organic_substitution_actual'],
        actual_yield=data['actual_yield'],
        actual_cost=data['actual_cost'],
        actual_profit=data['actual_profit'],
        verification_method=data['verification_method'],
        verified_by=data['verified_by'],
        verification_date=datetime.utcnow()
    )
    
    db.session.add(adoption_record)
    db.session.commit()
    
    return jsonify({'status': 'success', 'id': adoption_record.id})

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Create sample data if empty
        if FPO.query.count() == 0:
            fpo = FPO(name="Green Valley FPO", contact_person="Raj Kumar", phone="9876543210")
            db.session.add(fpo)
            
            # Add sample crops
            crops = [
                Crop(name="Wheat", growing_season_days=120, water_requirement=450, nitrogen_requirement=120, carbon_sequestration_potential=0.8),
                Crop(name="Rice", growing_season_days=140, water_requirement=1200, nitrogen_requirement=100, carbon_sequestration_potential=0.6),
                Crop(name="Maize", growing_season_days=110, water_requirement=600, nitrogen_requirement=150, carbon_sequestration_potential=1.0),
                Crop(name="Pulses", growing_season_days=90, water_requirement=350, nitrogen_requirement=40, carbon_sequestration_potential=1.2)
            ]
            for crop in crops:
                db.session.add(crop)
            
            db.session.commit()
    
    app.run(debug=True, host='0.0.0.0', port=5000)
