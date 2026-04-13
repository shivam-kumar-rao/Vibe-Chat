
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit

app = Flask(__name__)
# Secure secret key for Flask sessions
app.config['SECRET_KEY'] = 'antigravity-secret!'
# Initialize SocketIO with CORS allowed for local testing
socketio = SocketIO(app, cors_allowed_origins="*")

# State management
waiting_user = None
pairings = {}  # Maps sid -> partner_sid

@app.route('/')
def index():
    return render_template('index.html')

def leave_current_chat(sid):
    """Handles logic for a user leaving a chat or queue."""
    global waiting_user

    # If the user was in the queue, remove them
    if waiting_user == sid:
        waiting_user = None
        emit('status', {'msg': 'You left the queue.', 'status': 'idle'}, to=sid)
        return

    # If the user was in an active chat, notify partner and unpair
    if sid in pairings:
        partner_sid = pairings[sid]

        # Notify the partner
        emit('status', {'msg': 'Stranger disconnected.', 'status': 'disconnected'}, to=partner_sid)
        # Notify the user
        emit('status', {'msg': 'You left the chat.', 'status': 'idle'}, to=sid)

        # Remove both from pairings
        del pairings[sid]
        if partner_sid in pairings:
            del pairings[partner_sid]

@socketio.on('connect')
def connect():
    pass

@socketio.on('start')
def start_chat():
    global waiting_user
    sid = request.sid

    # If the user is already in a chat, cleanly disconnect them first
    if sid in pairings:
        leave_current_chat(sid)
    elif waiting_user == sid:
        # User is already waiting; do nothing further
        pass

    # Assign user to queue or match them
    if waiting_user is None:
        waiting_user = sid
        emit('status', {'msg': 'Waiting for a random stranger...', 'status': 'waiting'}, to=sid)
    elif waiting_user == sid:
        pass # Handle redundant clicks
    else:
        # Match found!
        partner_sid = waiting_user
        pairings[sid] = partner_sid
        pairings[partner_sid] = sid

        # Clear the queue
        waiting_user = None

        # Notify both users of successful match
        emit('status', {'msg': 'You joined the chat with a stranger!', 'status': 'matched'}, to=sid)
        emit('status', {'msg': 'Stranger joined the chat!', 'status': 'matched'}, to=partner_sid)

@socketio.on('message')
def handle_message(data):
    sid = request.sid
    # Only route the message if the user is actively paired
    if sid in pairings:
        partner_sid = pairings[sid]
        # Emit to partner
        emit('message', {'msg': data['msg'], 'type': 'stranger'}, to=partner_sid)
        # Broadcast back to self for display
        emit('message', {'msg': data['msg'], 'type': 'you'}, to=sid)

@socketio.on('send_image')
def handle_image(data):
    sid = request.sid
    if sid in pairings:
        partner_sid = pairings[sid]
        emit('image', {'image': data['image'], 'type': 'stranger'}, to=partner_sid)
        emit('image', {'image': data['image'], 'type': 'you'}, to=sid)

@socketio.on('leave')
def leave_event():
    # User manually clicked leave
    leave_current_chat(request.sid)

@socketio.on('disconnect')
def disconnect_event():
    # User closed browser tab or disconnected network
    leave_current_chat(request.sid)

if __name__ == '__main__':
    # Starts the web server using Werkzeug for local debug
    socketio.run(app, debug=True, port=5000)
