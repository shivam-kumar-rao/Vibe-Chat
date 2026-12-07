import os
import threading
import time
from math import radians, sin, cos, asin, sqrt

from flask import Flask, render_template, request
from flask_socketio import SocketIO

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-only-key')
# allow_unsafe_werkzeug=True is needed for dev server with SocketIO + Debug
socketio = SocketIO(
    app, 
    cors_allowed_origins="*",
    ping_timeout=60,   # Longer timeout for file uploads
    ping_interval=25,  # Frequent pings to keep connection alive
    async_mode=None,    # Let it auto-select (usually eventlet/gevent)
    max_http_buffer_size=10000000 # 10MB limit for files
)

# ─────────────────────────────────────────────────────────────────────────────
# Global State (Thread-Safe)
# ─────────────────────────────────────────────────────────────────────────────
queue_lock = threading.Lock()
waiting_queue = {}  # sid -> user_metadata
pairings = {}       # sid -> partner_sid
fallback_timers = {} # sid -> threading.Timer

# ─────────────────────────────────────────────────────────────────────────────
# City Lookups (Manual Mode)
# ─────────────────────────────────────────────────────────────────────────────
city_coords = {
    "Delhi": (28.6139, 77.2090), "Mumbai": (19.0760, 72.8777), "Bangalore": (12.9716, 77.5946),
    "London": (51.5074, -0.1278), "New York": (40.7128, -74.0060), "Tokyo": (35.6895, 139.6917),
    "Paris": (48.8566, 2.3522), "Dubai": (25.2048, 55.2708), "Singapore": (1.3521, 103.8198),
    "Sydney": (-33.8688, 151.2093), "Berlin": (52.5200, 13.4050), "Moscow": (55.7558, 37.6173)
}

def resolve_city_coords(city_name):
    return city_coords.get(city_name)

# ─────────────────────────────────────────────────────────────────────────────
# Utilities
# ─────────────────────────────────────────────────────────────────────────────
def haversine(lat1, lon1, lat2, lon2):
    R = 6371.0 # km
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    return R * 2 * asin(sqrt(max(0, min(1, a))))

def common_interests(a, b):
    return list(set(a) & set(b))

# ─────────────────────────────────────────────────────────────────────────────
# Matchmaking Engine
# ─────────────────────────────────────────────────────────────────────────────
def find_best_match(sid, user_data, relaxed=False):
    """
    Implements Priority Matchmaking:
    P1: Pref Gender + Shared Interest
    P2: Pref Gender + Any Interest
    P3: Any Gender + Shared Interest
    P4: Geolocation (Nearest)
    P5: Random (FIFO)
    """
    with queue_lock:
        candidates = [(csid, cd) for csid, cd in waiting_queue.items() if csid != sid]

    if not candidates:
        return None, None

    if relaxed:
        # 10s Fallback: Random Matching (FIFO)
        return candidates[0][0], _prep_match_info(user_data, candidates[0][1])

    u_interests = user_data.get('interests', [])
    u_pref = user_data.get('pref', 'any')
    u_gender = user_data.get('gender', 'other')
    u_geo = user_data.get('geo')

    def pref_ok(cd):
        target_gender = cd.get('gender', 'other')
        if u_pref == 'any': return True
        return target_gender == u_pref

    def has_interest(cd):
        return len(common_interests(u_interests, cd.get('interests', []))) > 0

    # Priority 1: Preferred Gender AND Shared Interest
    p1_pool = [(s, c) for s, c in candidates if pref_ok(c) and has_interest(c)]
    if p1_pool: return _pick_best(user_data, p1_pool)

    # Priority 2: Preferred Gender (any interest)
    p2_pool = [(s, c) for s, c in candidates if pref_ok(c)]
    if p2_pool: return _pick_best(user_data, p2_pool)

    # Priority 3: Shared Interest (any gender)
    p3_pool = [(s, c) for s, c in candidates if has_interest(c)]
    if p3_pool: return _pick_best(user_data, p3_pool)

    # Priority 4: Geolocation-Based (Nearest)
    if u_geo:
        geo_pool = [(s, c) for s, c in candidates if c.get('geo')]
        if geo_pool:
            geo_pool.sort(key=lambda x: haversine(u_geo[0], u_geo[1], x[1]['geo'][0], x[1]['geo'][1]))
            return geo_pool[0][0], _prep_match_info(user_data, geo_pool[0][1])

    # Priority 5: Fallback (FIFO)
    return candidates[0][0], _prep_match_info(user_data, candidates[0][1])

def _pick_best(user_data, pool):
    # Tiebreaker: Distance if available, else FIFO
    u_geo = user_data.get('geo')
    if u_geo:
        def sort_key(x):
            c_geo = x[1].get('geo')
            return haversine(u_geo[0], u_geo[1], c_geo[0], c_geo[1]) if c_geo else 999999
        pool.sort(key=sort_key)

    best_sid, best_data = pool[0]
    return best_sid, _prep_match_info(user_data, best_data)

def _prep_match_info(u1, u2):
    dist = None
    if u1.get('geo') and u2.get('geo'):
        dist = round(haversine(u1['geo'][0], u1['geo'][1], u2['geo'][0], u2['geo'][1]), 1)

    return {
        'shared_interests': common_interests(u1['interests'], u2['interests']),
        'distance_km': dist,
        'city_1': u1.get('city_name'),
        'city_2': u2.get('city_name')
    }

# ─────────────────────────────────────────────────────────────────────────────
# Socket Handlers
# ─────────────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('start')
def handle_start(data):
    sid = request.sid

    # 1. Cleanup old session
    leave_current(sid)

    # 2. Extract and resolve geo
    interests = data.get('interests', [])
    gender = data.get('gender', 'other')
    pref = data.get('pref', 'any')
    geo_mode = data.get('geo_mode', 'off') # 'gps', 'manual', 'off'

    geo = None
    city_name = None

    if geo_mode == 'gps':
        lat = data.get('lat')
        lng = data.get('lng')
        if lat is not None and lng is not None:
            geo = (float(lat), float(lng))
    elif geo_mode == 'manual':
        city_name = data.get('city')
        geo = resolve_city_coords(city_name)

    user_metadata = {
        'interests': interests,
        'gender': gender,
        'pref': pref,
        'geo': geo,
        'city_name': city_name,
        'joined_at': time.time()
    }

    # 3. Match attempt
    partner_sid, match_info = find_best_match(sid, user_metadata)

    if partner_sid:
        # Atomic population of pair
        with queue_lock:
            # Re-verify partner is still in queue
            if partner_sid in waiting_queue:
                del waiting_queue[partner_sid]
                # stop partner's timer
                t = fallback_timers.pop(partner_sid, None)
                if t: t.cancel()

                pairings[sid] = partner_sid
                pairings[partner_sid] = sid

                # Emit match
                match_payload = {
                    'status': 'matched',
                    'meta': _build_match_msg(match_info)
                }
                socketio.emit('match_found', match_payload, to=sid)
                socketio.emit('match_found', match_payload, to=partner_sid)
                return

    # 4. Enter queue if no match
    with queue_lock:
        waiting_queue[sid] = user_metadata
        socketio.emit('status', {'msg': 'Searching...', 'status': 'waiting'}, to=sid)

    # 5. Start 10s fallback timer
    timer = threading.Timer(10.0, trigger_fallback, [sid])
    timer.daemon = True
    fallback_timers[sid] = timer
    timer.start()

def trigger_fallback(sid):
    with queue_lock:
        if sid not in waiting_queue: return
        user_metadata = waiting_queue[sid]

    # Relaxed search
    partner_sid, match_info = find_best_match(sid, user_metadata, relaxed=True)

    if partner_sid:
        with queue_lock:
            if partner_sid in waiting_queue and sid in waiting_queue:
                del waiting_queue[sid]

                del waiting_queue[partner_sid]

                pairings[sid] = partner_sid
                pairings[partner_sid] = sid

                match_payload = {
                    'status': 'matched',
                    'meta': _build_match_msg(match_info)
                }
                socketio.emit('match_found', match_payload, to=sid)
                socketio.emit('match_found', match_payload, to=partner_sid)

def _build_match_msg(info):
    parts = []
    if info['shared_interests']:
        parts.append(f"Shared: {', '.join(info['shared_interests'][:3])}")
    if info['distance_km'] is not None:
        parts.append(f"~{info['distance_km']}km away")
    elif info['city_1'] and info['city_2']:
        parts.append(f"Connected {info['city_1']} & {info['city_2']}")

    return " | ".join(parts) if parts else "Connected with a stranger"

@socketio.on('disconnect')
def handle_disconnect():
    sid = request.sid
    print(f"[DISCONNECT] SID: {sid} cleaned up.")
    leave_current(sid)

def leave_current(sid):
    """ Aggressive cleanup of user state to prevent ghosting """
    with queue_lock:
        # 1. Notify partner before deleting record
        partner_sid = pairings.get(sid)
        if partner_sid:
            socketio.emit('status', {
                'msg': 'Stranger disconnected.', 
                'status': 'disconnected'
            }, to=partner_sid)
            # Remove partner's link back to us
            pairings.pop(partner_sid, None)
        
        # 2. Complete removal from all state dictionaries
        pairings.pop(sid, None)
        waiting_queue.pop(sid, None)
        
        # 3. Stop and remove timers
        timer = fallback_timers.pop(sid, None)
        if timer:
            try:
                timer.cancel()
            except:
                pass

@socketio.on('leave')
def handle_leave():
    leave_current(request.sid)

@socketio.on('message')

def handle_message(data):
    sid = request.sid
    if sid in pairings:
        socketio.emit('message', {'msg': data['msg'], 'type': 'stranger'}, to=pairings[sid])
        socketio.emit('message', {'msg': data['msg'], 'type': 'you'}, to=sid)

@socketio.on('send_file')
def handle_send_file(data):
    sid = request.sid
    if sid not in pairings:
        return

    partner_sid = pairings[sid]
    # Offload the broadcast to a background task to keep the socket thread responsive
    socketio.start_background_task(broadcast_file_task, sid, partner_sid, data)

def broadcast_file_task(sid, partner_sid, data):
    try:
        payload = {
            'fileData': data.get('fileData'),
            'fileType': data.get('fileType'),
            'fileName': data.get('fileName'),
        }
        # Send to partner
        socketio.emit('receive_file', {**payload, 'type': 'stranger'}, to=partner_sid)
        # Send back to self
        socketio.emit('receive_file', {**payload, 'type': 'you'}, to=sid)
    except Exception as e:
        print(f"[FILE_ERROR] {e}")



if __name__ == '__main__':
    socketio.run(app, debug=True, port=5000, allow_unsafe_werkzeug=True)
