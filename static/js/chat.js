/**
 * chat.js - Socket.IO Communication & Chat Interactions
 */

const socket = io();

// ── Socket Event Listeners ──

socket.on('connect', () => {
    window.updateStatus('idle', 'Ready');
});

socket.on('disconnect', () => {
    window.updateStatus('disconnected', 'Disconnected');
});

socket.on('status', data => {
    window.updateStatus(data.status, data.msg);
    if (data.status === 'waiting') {
        window.togglePanels(false);
        appendSystem(data.msg);
    }
    if (data.status === 'disconnected') {
        appendSystem(data.msg);
        setTimeout(() => window.togglePanels(true), 2000);
    }
});

socket.on('match_found', data => {
    window.togglePanels(false);
    window.updateStatus('matched', 'Matched!');
    appendSystem("✨ Found a Match!");
    if (data.meta) appendSystem(data.meta, 'text-indigo-400');
});

socket.on('message', data => {
    appendMessage(data.msg, data.type);
});

socket.on('receive_file', data => {
    appendFile(data);
});


// ── Outgoing Actions ──

function startSearch() {
    const payload = {
        interests: interests,
        gender: document.getElementById('gender-select').value,
        pref: document.getElementById('pref-select').value,
        geo_mode: locMode,
        lat: gpsData.lat,
        lng: gpsData.lng,
        city: selectedCityData.name
    };
    socket.emit('start', payload);
}

function sendMessage() {
    const inp = document.getElementById('msg-input');
    if (inp.value.trim()) {
        socket.emit('message', { msg: inp.value });
        inp.value = '';
    }
}

// ── Chat Interaction Listeners ──

document.addEventListener('DOMContentLoaded', () => {
    const startBtn = document.getElementById('start-btn');
    if (startBtn) startBtn.addEventListener('click', startSearch);

    const nextBtn = document.getElementById('next-btn');
    if (nextBtn) nextBtn.addEventListener('click', startSearch);

    const leaveBtn = document.getElementById('leave-btn');
    if (leaveBtn) {
        leaveBtn.addEventListener('click', () => {
            socket.emit('leave');
            window.togglePanels(true);
            window.updateStatus('idle', 'Ready');
        });
    }

    const sendBtn = document.getElementById('send-btn');
    if (sendBtn) sendBtn.addEventListener('click', sendMessage);

    const msgInput = document.getElementById('msg-input');
    if (msgInput) {
        msgInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                sendMessage();
            }
        });
    }

    const attachBtn = document.getElementById('attachBtn');
    const fileInput = document.getElementById('chatFileInput');
    if (attachBtn && fileInput) {
        attachBtn.addEventListener('click', () => fileInput.click());
        fileInput.addEventListener('change', handleFileSelect);
    }
});

function handleFileSelect(e) {
    const file = e.target.files[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (event) => {
        const base64Str = event.target.result;
        const fileType = file.type.startsWith('image/') ? 'image' : 'pdf';
        socket.emit('send_file', {
            fileData: base64Str,
            fileType: fileType,
            fileName: file.name
        });
    };
    reader.readAsDataURL(file);
    e.target.value = ''; // Reset input to allow same file re-selection
}


// ── Chat UI Renderers ──

function appendMessage(msg, type) {
    const msgs = document.getElementById('messages');
    const div = document.createElement('div');
    div.className = `flex ${type === 'you' ? 'justify-end' : 'justify-start'}`;
    div.innerHTML = `<div class="max-w-[80%] p-3 rounded-2xl ${type === 'you' ? 'btn-gradient text-white rounded-tr-none' : 'bg-slate-700 text-slate-100 rounded-tl-none'} shadow-md text-sm">${msg}</div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
}

function appendSystem(msg, colorSubclass = 'text-slate-500') {
    const msgs = document.getElementById('messages');
    const div = document.createElement('div');
    div.className = `text-center p-2 text-xs font-semibold ${colorSubclass}`;
    div.textContent = msg;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
}

function appendFile(data) {
    const msgs = document.getElementById('messages');
    const div = document.createElement('div');
    div.className = `flex ${data.type === 'you' ? 'justify-end' : 'justify-start'}`;
    
    let content = '';
    if (data.fileType === 'image') {
        content = `<img src="${data.fileData}" class="chat-img rounded-lg shadow-sm border border-slate-600 cursor-pointer hover:opacity-90 transition-opacity" style="max-width: 250px;">`;
    } else if (data.fileType === 'pdf') {
        content = `
            <div class="flex items-center gap-3 bg-slate-800 p-3 rounded-xl border border-slate-600 min-w-[200px]">
                <div class="p-2 bg-red-500/20 text-red-500 rounded-lg">
                    <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
                    </svg>
                </div>
                <div class="flex-1 overflow-hidden">
                    <p class="text-xs font-bold truncate text-slate-200">${data.fileName}</p>
                    <a href="${data.fileData}" download="${data.fileName}" class="text-[10px] text-indigo-400 font-bold hover:underline">Download PDF</a>
                </div>
            </div>`;
    }

    div.innerHTML = `<div class="max-w-[80%] p-1 rounded-2xl ${data.type === 'you' ? 'btn-gradient rounded-tr-none' : 'bg-slate-700/50 rounded-tl-none border border-slate-600'} shadow-md overflow-hidden">${content}</div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
}

