/**
 * main.js - Matchmaking UI & Location Logic
 */

let interests = [];
let locMode = 'manual'; 
let gpsData = { lat: null, lng: null };
let selectedCityData = { name: null, lat: null, lng: null };

// DOM Elements
const interestInput = document.getElementById('interest-input');
const tagContainer = document.getElementById('tag-container');
const cityInput = document.getElementById('city-input');
const citySuggestions = document.getElementById('city-suggestions');
const geoInfo = document.getElementById('geo-info');
const welcomePanel = document.getElementById('welcome-panel');
const chatPanel = document.getElementById('chat-panel');
const messagesEl = document.getElementById('messages');
const statusDot = document.getElementById('status-dot');
const statusText = document.getElementById('status-text');

// ── Interest Tag Logic ──
if (interestInput) {
    interestInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            const val = interestInput.value.trim().toLowerCase();
            if (val && !interests.includes(val) && interests.length < 10) {
                interests.push(val);
                renderTags();
            }
            interestInput.value = '';
        }
    });
}

function renderTags() {
    tagContainer.querySelectorAll('.tag-badge').forEach(el => el.remove());
    interests.forEach(tag => {
        const badge = document.createElement('div');
        badge.className = 'tag-badge interest-pill px-3 py-1 rounded-lg text-xs font-bold flex items-center gap-2';
        badge.innerHTML = `${tag} <span onclick="removeTag('${tag}')" class="cursor-pointer opacity-70 hover:opacity-100">✕</span>`;
        tagContainer.insertBefore(badge, interestInput);
    });
}

window.removeTag = (tag) => {
    interests = interests.filter(t => t !== tag);
    renderTags();
};

// ── Location & Geocoding Logic ──
let debounceTimer;
if (cityInput) {
    cityInput.addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        const query = e.target.value.trim();
        if (query.length < 3) {
            citySuggestions.classList.add('hidden');
            return;
        }
        debounceTimer = setTimeout(() => fetchCitySuggestions(query), 400);
    });
}

async function fetchCitySuggestions(query) {
    try {
        const response = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&addressdetails=1&limit=5`);
        const data = await response.json();
        renderSuggestions(data);
    } catch (err) {
        console.error("Geocoding error:", err);
    }
}

function renderSuggestions(data) {
    citySuggestions.innerHTML = '';
    if (data.length === 0) {
        citySuggestions.classList.add('hidden');
        return;
    }
    data.forEach(item => {
        const div = document.createElement('div');
        div.className = 'px-4 py-3 hover:bg-white/10 cursor-pointer text-sm border-b border-white/5 last:border-0 transition-colors';
        const label = item.display_name.split(',').slice(0, 3).join(',');
        div.textContent = label;
        div.onclick = () => selectCity(label, item.lat, item.lon);
        citySuggestions.appendChild(div);
    });
    citySuggestions.classList.remove('hidden');
}

function selectCity(name, lat, lon) {
    cityInput.value = name;
    selectedCityData = { name, lat: parseFloat(lat), lng: parseFloat(lon) };
    citySuggestions.classList.add('hidden');
    gpsData = { lat: selectedCityData.lat, lng: selectedCityData.lng };
    geoInfo.textContent = `📍 Matching in ${name}`;
    geoInfo.classList.remove('hidden');
}

document.addEventListener('click', (e) => {
    if (cityInput && !cityInput.contains(e.target) && !citySuggestions.contains(e.target)) {
        citySuggestions.classList.add('hidden');
    }
});

async function reverseGeocode(lat, lon) {
    try {
        const response = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lon}`);
        const data = await response.json();
        const city = data.address.city || data.address.town || data.address.village || data.address.state || "Current Location";
        cityInput.value = city;
        selectedCityData = { name: city, lat, lng: lon };
        geoInfo.textContent = `📍 Matching in ${city}`;
        geoInfo.classList.remove('hidden');
    } catch (err) {
        console.error("Reverse geocoding error:", err);
    }
}

window.setLocMode = (mode) => {
    locMode = mode;
    ['mode-gps', 'mode-manual', 'mode-off'].forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            el.classList.remove('bg-indigo-600');
            if (id === 'mode-' + mode) el.classList.add('bg-indigo-600');
        }
    });

    const cityContainer = document.getElementById('city-container');
    if (cityContainer) cityContainer.classList.toggle('hidden', mode === 'off');

    if (mode === 'off') {
        geoInfo.classList.add('hidden');
        gpsData = { lat: null, lng: null };
    }

    if (mode === 'gps') {
        cityInput.disabled = true;
        cityInput.placeholder = "Detecting location...";
        navigator.geolocation.getCurrentPosition(
            res => {
                const lat = res.coords.latitude;
                const lon = res.coords.longitude;
                gpsData = { lat, lng: lon };
                document.getElementById('geo-error').classList.add('hidden');
                reverseGeocode(lat, lon);
            },
            err => {
                document.getElementById('geo-error').textContent = "⚠️ GPS Access Denied. Switch to Manual.";
                document.getElementById('geo-error').classList.remove('hidden');
                setLocMode('manual');
            }
        );
    } else if (mode === 'manual') {
        cityInput.disabled = false;
        cityInput.placeholder = "Type your city...";
        citySuggestions.classList.add('hidden');
        document.getElementById('geo-error').classList.add('hidden');
        if (selectedCityData.name) {
            cityInput.value = selectedCityData.name;
            geoInfo.classList.remove('hidden');
        }
    }
}

// ── UI State Helpers ──
window.togglePanels = (isWelcome) => {
    if (isWelcome) {
        chatPanel.classList.add('hidden', 'opacity-0');
        welcomePanel.classList.remove('hidden', 'opacity-0');
        messagesEl.innerHTML = '';
    } else {
        welcomePanel.classList.add('hidden', 'opacity-0');
        chatPanel.classList.remove('hidden', 'opacity-0');
    }
}

window.updateStatus = (status, text) => {
    statusDot.className = "w-3 h-3 rounded-full transition-all";
    if (status === 'matched') statusDot.classList.add('bg-green-500', 'shadow-[0_0_8px_#22c55e]');
    else if (status === 'waiting') statusDot.classList.add('bg-indigo-500', 'shadow-[0_0_8px_#6366f1]', 'animate-pulse');
    else if (status === 'idle') statusDot.classList.add('bg-yellow-500', 'shadow-[0_0_8px_#eab308]');
    else statusDot.classList.add('bg-red-500', 'shadow-[0_0_8px_#ef4444]');
    statusText.textContent = text;
}

// Initial state
document.addEventListener('DOMContentLoaded', () => {
    setLocMode('manual');
});
