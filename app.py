# app.py
from flask import Flask, request, jsonify, session
from flask_cors import CORS
import pyodbc

app = Flask(__name__)
app.secret_key = 'super_secret_key' 

# ALLOW ALL ORIGINS FOR TESTING (Fixes the "Not fetching" issue)
CORS(app, supports_credentials=True, resources={r"/*": {"origins": "*"}}) 

# ... (Rest of your configuration and DB connection remain the same)
# ==========================================
# CONFIGURATION
# ==========================================
CONN_STR = (
    "Driver={ODBC Driver 17 for SQL Server};"
    "Server=DESKTOP-RN767K4\\SQLEXPRESS;" 
    "Database=ResumeBuilderDB;"
    "UID=sa;"
    "PWD=thithivade;"
)

def get_db_connection():
    return pyodbc.connect(CONN_STR)

# ==========================================
# AUTHENTICATION ROUTES
# ==========================================

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        sql = """
            INSERT INTO Users (UserName, FirstName, LastName, Password, Email, PhoneNo)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        cursor.execute(sql, (
            data['userName'], data['firstName'], data['lastName'], 
            data['password'], data['email'], data['phone']
        ))
        conn.commit()
        return jsonify({"message": "Registration successful"}), 201
    except pyodbc.IntegrityError:
        return jsonify({"error": "Username already exists"}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Simple query (Plain text password for this demo - Use Hashing in production!)
        cursor.execute("SELECT UserID, FirstName, LastName FROM Users WHERE UserName=? AND Password=?", 
                      (data['userName'], data['password']))
        user = cursor.fetchone()
        
        if user:
            session['user_id'] = user.UserID
            session['user_name'] = user.FirstName
            return jsonify({"message": "Login successful", "user": {"id": user.UserID, "name": user.FirstName}}), 200
        else:
            return jsonify({"error": "Invalid credentials"}), 401
    finally:
        conn.close()

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"}), 200

# ==========================================
# DASHBOARD ROUTE
# ==========================================
# In app.py

@app.route('/api/dashboard-data', methods=['GET'])
def dashboard_data():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    stats = {
        'resume_count': 0,
        'experience': [],
        'locations': [],
        'education': []
    }
    
    try:
        # Debug 1: Check Connection
        print("--- DASHBOARD DEBUG START ---")
        
        # 1. Count Resumes
        try:
            print("Querying Resumes count...")
            cursor.execute("SELECT COUNT(*) FROM Resumes") 
            stats['resume_count'] = cursor.fetchone()[0]
            print(f"Resumes found: {stats['resume_count']}")
        except Exception as e:
            print(f"ERROR Counting Resumes: {e}")

        # 2. Experience
        try:
            print("Querying Experience...")
            # Make sure these column names match YOUR SQL Database exactly!
            cursor.execute("SELECT TOP 5 JobTitle, Company, StartDate, EndDate FROM Experience")
            rows = cursor.fetchall()
            stats['experience'] = []
            for r in rows:
                # Simple calculation for display
                stats['experience'].append({
                    "title": r.JobTitle, 
                    "company": r.Company, 
                    "years": "View Details" # Simplified to avoid date math errors
                })
            print(f"Experience entries found: {len(stats['experience'])}")
        except Exception as e:
            print(f"ERROR Querying Experience: {e}")

        # 3. Location Chart
        try:
            print("Querying Locations...")
            cursor.execute("SELECT Location, COUNT(*) as Count FROM Resumes GROUP BY Location")
            stats['locations'] = [{"location": r[0], "count": r[1]} for r in cursor.fetchall()]
            print(f"Locations found: {len(stats['locations'])}")
        except Exception as e:
            print(f"ERROR Querying Locations: {e}")

        # 4. Education
        try:
            print("Querying Education...")
            cursor.execute("SELECT TOP 5 Degree, Institution, Year FROM Education")
            stats['education'] = [{"degree": r[0], "inst": r[1], "year": r[2]} for r in cursor.fetchall()]
            print(f"Education entries found: {len(stats['education'])}")
        except Exception as e:
            print(f"ERROR Querying Education: {e}")

        print("--- DASHBOARD DEBUG END ---")
        return jsonify(stats), 200

    except Exception as e:
        print(f"CRITICAL DB ERROR: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# ==========================================
# RESUME CRUD (Updated with UserID)
# ==========================================
@app.route('/api/save-resume', methods=['POST'])
def save_resume():
    data = request.json
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get logged in user or default to NULL
    user_id = session.get('user_id')

    try:
        sql_resume = """
            INSERT INTO Resumes (UserID, FullName, JobTitle, Email, Phone, Location, Website, LinkedIn, GitHub, Facebook, YouTube, Objective, Declaration)
            OUTPUT INSERTED.ResumeID
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            user_id,
            data.get('fullName'), data.get('jobTitle'), data.get('email'),
            data.get('phone'), data.get('location'), data.get('website'),
            data.get('linkedin'), data.get('github'), data.get('facebook'),
            data.get('youtube'), data.get('objective'), data.get('declaration')
        )
        cursor.execute(sql_resume, params)
        resume_id = cursor.fetchone()[0]

        # Insert Child Data (Same function from your original code)
        insert_child_data(cursor, resume_id, data)

        conn.commit()
        return jsonify({"message": "Resume saved!", "resume_id": resume_id}), 201

    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# Re-use your existing child data function
def insert_child_data(cursor, resume_id, data):
    for exp in data.get('experience', []):
        cursor.execute("INSERT INTO Experience (ResumeID, JobTitle, Company, StartDate, EndDate, IsCurrent, Description) VALUES (?,?,?,?,?,?,?)", 
        (resume_id, exp['title'], exp['company'], exp['start'], exp['end'], exp['current'], exp['desc']))

    for edu in data.get('education', []):
        cursor.execute("INSERT INTO Education (ResumeID, Degree, Institution, Year, GPA) VALUES (?,?,?,?,?)", 
        (resume_id, edu['degree'], edu['inst'], edu['year'], edu['gpa']))

    for proj in data.get('projects', []):
        cursor.execute("INSERT INTO Projects (ResumeID, ProjectName, Technologies, Url, Description) VALUES (?,?,?,?,?)", 
        (resume_id, proj['name'], proj['tech'], proj['url'], proj['desc']))

    for s in data.get('skills', {}).get('personal', []):
        cursor.execute("INSERT INTO Skills (ResumeID, SkillType, SkillName) VALUES (?, 'personal', ?)", (resume_id, s))
    for s in data.get('skills', {}).get('professional', []):
        cursor.execute("INSERT INTO Skills (ResumeID, SkillType, SkillName) VALUES (?, 'professional', ?)", (resume_id, s))
    for s in data.get('skills', {}).get('technical', []):
        cursor.execute("INSERT INTO Skills (ResumeID, SkillType, SkillName) VALUES (?, 'technical', ?)", (resume_id, s))

    for lang in data.get('languages', []):
        cursor.execute("INSERT INTO Languages (ResumeID, LanguageName) VALUES (?, ?)", (resume_id, lang))
    
    for hobby in data.get('hobbies', []):
        cursor.execute("INSERT INTO Hobbies (ResumeID, HobbyName) VALUES (?, ?)", (resume_id, hobby))

if __name__ == '__main__':
    app.run(debug=True, port=5000)