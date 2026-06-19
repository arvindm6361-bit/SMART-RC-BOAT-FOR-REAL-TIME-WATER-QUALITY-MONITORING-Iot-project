from flask import Flask, render_template, jsonify
import threading
import time
from datetime import datetime
from collections import deque
import sqlite3
import os

app = Flask(__name__)

# Database configuration
DB_NAME = 'sensor_data.db'

# Initialize data structures
sensor_data = {
    'temperature': deque(maxlen=10),
    'tds': deque(maxlen=10),
    'ph': deque(maxlen=10),
    'turbidity': deque(maxlen=10),
    'conductivity': deque(maxlen=10)
}

timestamps = deque(maxlen=10)
current_values = {
    'temperature': 0.0,
    'tds': 0,
    'ph': 0.0,
    'turbidity': 0,
    'conductivity': 0
}

def init_database():
    """Initialize the SQLite database and create tables"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    # Create sensor_data table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sensor_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            temperature REAL,
            tds REAL,
            ph REAL,
            turbidity REAL,
            conductivity REAL
        )
    ''')
    
    # Create sensor_settings table for units and ranges
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sensor_settings (
            id INTEGER PRIMARY KEY,
            sensor_name TEXT UNIQUE,
            unit TEXT,
            min_value REAL,
            max_value REAL
        )
    ''')
    
    # Insert default sensor settings if they don't exist
    default_settings = [
        ('temperature', '°C', 0, 50),
        ('tds', 'ppm', 0, 1000),
        ('ph', 'pH', 0, 14),
        ('turbidity', 'NTU', 0, 100),
        ('conductivity', 'μS/cm', 0, 1000)
    ]
    
    cursor.executemany('''
        INSERT OR IGNORE INTO sensor_settings (sensor_name, unit, min_value, max_value)
        VALUES (?, ?, ?, ?)
    ''', default_settings)
    
    conn.commit()
    conn.close()
    print("Database initialized successfully")

def save_sensor_data(temperature, tds, ph, turbidity, conductivity):
    """Save sensor data to SQLite database"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO sensor_readings 
            (temperature, tds, ph, turbidity, conductivity)
            VALUES (?, ?, ?, ?, ?)
        ''', (temperature, tds, ph, turbidity, conductivity))
        
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Error saving sensor data to database: {e}")
        return False

def get_recent_sensor_data(limit=10):
    """Get recent sensor data from database for chart history"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                strftime('%H:%M:%S', timestamp) as time,
                temperature,
                tds,
                ph,
                turbidity,
                conductivity
            FROM sensor_readings 
            ORDER BY timestamp DESC 
            LIMIT ?
        ''', (limit,))
        
        rows = cursor.fetchall()
        conn.close()
        
        # Reverse to get chronological order
        rows.reverse()
        
        return rows
    except Exception as e:
        print(f"Error reading sensor data from database: {e}")
        return []

def get_sensor_settings():
    """Get sensor units and ranges from database"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        cursor.execute('SELECT sensor_name, unit, min_value, max_value FROM sensor_settings')
        rows = cursor.fetchall()
        conn.close()
        
        settings = {}
        for row in rows:
            sensor_name, unit, min_val, max_val = row
            settings[sensor_name] = {
                'unit': unit,
                'min': min_val,
                'max': max_val
            }
        
        return settings
    except Exception as e:
        print(f"Error reading sensor settings from database: {e}")
        return {}

def get_database_stats():
    """Get database statistics"""
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        # Get total records count
        cursor.execute('SELECT COUNT(*) FROM sensor_readings')
        total_records = cursor.fetchone()[0]
        
        # Get first and last record timestamps
        cursor.execute('SELECT MIN(timestamp), MAX(timestamp) FROM sensor_readings')
        min_max = cursor.fetchone()
        first_record = min_max[0] if min_max[0] else 'No data'
        last_record = min_max[1] if min_max[1] else 'No data'
        
        conn.close()
        
        return {
            'total_records': total_records,
            'first_record': first_record,
            'last_record': last_record
        }
    except Exception as e:
        print(f"Error getting database stats: {e}")
        return {}

# Initialize with some default values
def initialize_sensor_data():
    """Initialize with data from database"""
    recent_data = get_recent_sensor_data(10)
    
    if recent_data:
        # Load recent data into deques
        for row in recent_data:
            time_str, temp, tds_val, ph_val, turb, cond = row
            timestamps.append(time_str)
            sensor_data['temperature'].append(temp)
            sensor_data['tds'].append(tds_val)
            sensor_data['ph'].append(ph_val)
            sensor_data['turbidity'].append(turb)
            sensor_data['conductivity'].append(cond)
        
        # Set current values to the most recent reading
        if recent_data:
            last_row = recent_data[-1]
            current_values['temperature'] = last_row[1]
            current_values['tds'] = last_row[2]
            current_values['ph'] = last_row[3]
            current_values['turbidity'] = last_row[4]
            current_values['conductivity'] = last_row[5]
    else:
        # Add initial timestamp and zeros if no data in database
        timestamps.append(datetime.now().strftime('%H:%M:%S'))
        for sensor in sensor_data:
            sensor_data[sensor].append(0.0)

def parse_sensor_data(data_string):
    """Parse sensor data from string format"""
    try:
        sensors = {}
        pairs = data_string.strip().split(',')
        for pair in pairs:
            if ':' in pair:
                key, value = pair.split(':')
                key = key.strip().lower()
                sensors[key] = float(value)
        
        mapping = {
            'temp': 'temperature',
            'tds': 'tds',
            'ph': 'ph',
            'turb': 'turbidity',
            'cond': 'conductivity'
        }
        
        result = {}
        for old_key, new_key in mapping.items():
            if old_key in sensors:
                result[new_key] = sensors[old_key]
        
        return result
    except Exception as e:
        print(f"Error parsing sensor data: {e}")
        return None

def read_sensor_data():
    """Main function to read and update sensor data"""
    while True:
        try:
            sensor_values = None
            
            # Try to read from actual sensors
            try:
                # Import and read from your serial module
                from serial_test import ReadData
                data = ReadData()
                if data:
                    print(f"Raw sensor data: {data}")
                    sensor_values = parse_sensor_data(data)
            except ImportError:
                print("Serial module not available - waiting for sensor connection")
            except Exception as e:
                print(f"Error reading from serial: {e}")
            
            # Update data structures if we have sensor values
            if sensor_values:
                # Save to database
                save_sensor_data(
                    sensor_values.get('temperature', 0),
                    sensor_values.get('tds', 0),
                    sensor_values.get('ph', 0),
                    sensor_values.get('turbidity', 0),
                    sensor_values.get('conductivity', 0)
                )
                
                # Update current values
                for sensor, value in sensor_values.items():
                    current_values[sensor] = value
                    sensor_data[sensor].append(value)
                
                # Add timestamp
                timestamps.append(datetime.now().strftime('%H:%M:%S'))
                print(f"Updated sensor data at {timestamps[-1]}: {current_values}")
            else:
                print("No sensor data received - waiting for connection...")
            
            time.sleep(2)  # Update every 2 seconds
            
        except Exception as e:
            print(f"Error in sensor reading thread: {e}")
            time.sleep(5)

@app.route('/')
def index():
    """Main dashboard page"""
    return render_template('index.html')

@app.route('/api/sensor_data')
def get_sensor_data():
    return jsonify({
        'current_values': current_values,
        'history': {sensor: list(data) for sensor, data in sensor_data.items()},
        'timestamps': list(timestamps)
    })

@app.route('/api/sensor_units')
def get_sensor_units():
    """API endpoint for sensor units and ranges"""
    settings = get_sensor_settings()
    return jsonify(settings)

@app.route('/api/status')
def get_status():
    """API endpoint for system status"""
    db_stats = get_database_stats()
    return jsonify({
        'status': 'running',
        'sensors_connected': any(value != 0 for value in current_values.values()),
        'last_update': timestamps[-1] if timestamps else 'Never',
        'data_points': len(timestamps),
        'database_stats': db_stats
    })

@app.route('/api/history')
def get_history():
    """API endpoint to get historical data"""
    try:
        limit = request.args.get('limit', 100, type=int)
        recent_data = get_recent_sensor_data(limit)
        
        history = {
            'timestamps': [row[0] for row in recent_data],
            'temperature': [row[1] for row in recent_data],
            'tds': [row[2] for row in recent_data],
            'ph': [row[3] for row in recent_data],
            'turbidity': [row[4] for row in recent_data],
            'conductivity': [row[5] for row in recent_data]
        }
        
        return jsonify(history)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Initialize database
    init_database()
    
    # Initialize with data from database
    initialize_sensor_data()
    
    # Start sensor reading thread
    sensor_thread = threading.Thread(target=read_sensor_data, daemon=True)
    sensor_thread.start()
    
    print("Starting Flask application...")
    print("Dashboard available at: http://localhost:5000")
    print("Database file:", DB_NAME)
    print("API endpoints:")
    print("  - http://localhost:5000/api/sensor_data")
    print("  - http://localhost:5000/api/sensor_units")
    print("  - http://localhost:5000/api/status")
    print("  - http://localhost:5000/api/history")
    print("")
    print("Waiting for sensor data...")
    print("The dashboard will display zeros until real sensor data is received.")
    
    app.run(debug=True, host='0.0.0.0', port=5555, use_reloader=False)
