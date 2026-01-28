// 视频字幕翻译工具 - 前端逻辑

// 状态
const state = {
    projectId: null,
    clientId: Math.random().toString(36).substring(7),
    subtitles: [],
    chapters: [],
    duration: 0,
    ws: null,
    apiKey: localStorage.getItem('apiKey') || ''
};

// DOM 元素
const elements = {
    videoPlayer: document.getElementById('videoPlayer'),
    videoPlaceholder: document.getElementById('videoPlaceholder'),
    timeline: document.getElementById('timeline'),
    currentTime: document.getElementById('currentTime'),
    videoDuration: document.getElementById('videoDuration'),
    subtitleList: document.getElementById('subtitleList'),
    chapterList: document.getElementById('chapterList'),
    progressBar: document.getElementById('progressBar'),
    progressFill: document.getElementById('progressFill'),
    progressText: document.getElementById('progressText'),
    urlInput: document.getElementById('urlInput'),
    uploadZone: document.getElementById('uploadZone'),
    fileInput: document.getElementById('fileInput'),
    clipStart: document.getElementById('clipStart'),
    clipEnd: document.getElementById('clipEnd'),
    translateMode: document.getElementById('translateMode'),
    settingsModal: document.getElementById('settingsModal'),
    apiKeyInput: document.getElementById('apiKeyInput')
};

// 初始化 WebSocket
function initWebSocket() {
    state.ws = new WebSocket(`ws://${location.host}/ws/${state.clientId}`);

    state.ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleMessage(data);
    };

    state.ws.onclose = () => {
        setTimeout(initWebSocket, 3000);
    };
}

// 处理 WebSocket 消息
function handleMessage(data) {
    switch (data.type) {
        case 'progress':
            showProgress(data.message, data.percent);
            break;

        case 'subtitle_update':
            updateSubtitles(data.subtitles, data.start_index);
            showProgress(`翻译中...`, data.percent);
            break;

        case 'complete':
            handleComplete(data);
            break;

        case 'error':
            alert(`错误: ${data.message}`);
            hideProgress();
            break;
    }
}

// 显示进度
function showProgress(message, percent) {
    elements.progressBar.style.display = 'block';
    elements.progressFill.style.width = `${percent}%`;
    elements.progressText.textContent = `${message} (${percent}%)`;
}

function hideProgress() {
    elements.progressBar.style.display = 'none';
    elements.progressText.textContent = '';
}

// 处理完成事件
function handleComplete(data) {
    hideProgress();

    if (data.stage === 'download' || data.stage === 'upload') {
        state.projectId = data.project_id;

        if (data.video_path) {
            elements.videoPlayer.src = data.video_path;
            elements.videoPlaceholder.style.display = 'none';
            elements.videoPlayer.style.display = 'block';
        }

        if (data.subtitles && data.subtitles.length > 0) {
            state.subtitles = data.subtitles;
            renderSubtitles();
        }

        if (data.duration) {
            state.duration = data.duration;
            elements.clipEnd.value = formatTime(data.duration);
        }
    }

    if (data.stage === 'translate') {
        if (data.subtitles) {
            state.subtitles = data.subtitles;
            renderSubtitles();
        }
        alert('翻译完成!');
    }

    if (data.stage === 'chapters') {
        state.chapters = data.chapters;
        renderChapters();
    }

    if (data.stage === 'export') {
        if (data.download_url) {
            const a = document.createElement('a');
            a.href = data.download_url;
            a.download = '';
            a.click();
            alert('导出完成!');
        }
    }
}

// 渲染字幕列表
function renderSubtitles() {
    if (state.subtitles.length === 0) {
        elements.subtitleList.innerHTML = '<p style="padding: 15px; color: #666;">暂无字幕</p>';
        return;
    }

    elements.subtitleList.innerHTML = state.subtitles.map((sub, index) => `
        <div class="subtitle-item" data-index="${index}" onclick="jumpToTime(${sub.start_ms / 1000})">
            <div class="subtitle-time">${formatTimeMs(sub.start_ms)} → ${formatTimeMs(sub.end_ms)}</div>
            <div class="subtitle-text">${sub.text}</div>
            <div class="subtitle-translated">${sub.translated || ''}</div>
        </div>
    `).join('');
}

// 更新部分字幕
function updateSubtitles(newSubs, startIndex) {
    for (let i = 0; i < newSubs.length; i++) {
        if (startIndex + i < state.subtitles.length) {
            state.subtitles[startIndex + i] = newSubs[i];
        }
    }

    // 只更新变化的部分
    newSubs.forEach((sub, i) => {
        const item = document.querySelector(`.subtitle-item[data-index="${startIndex + i}"]`);
        if (item) {
            const translatedEl = item.querySelector('.subtitle-translated');
            if (translatedEl) {
                translatedEl.textContent = sub.translated || '';
            }
        }
    });
}

// 渲染章节列表
function renderChapters() {
    if (state.chapters.length === 0) {
        elements.chapterList.innerHTML = '<p style="padding: 15px; color: #666;">暂无章节</p>';
        return;
    }

    elements.chapterList.innerHTML = state.chapters.map((ch, index) => `
        <div class="chapter-item">
            <input type="checkbox" id="chapter-${index}" onchange="onChapterSelect(${index})">
            <div class="chapter-info" onclick="jumpToChapter(${index})">
                <div class="chapter-title">${ch.title}</div>
                <div class="chapter-time">[${ch.start_time} - ${ch.end_time}]</div>
            </div>
        </div>
    `).join('');
}

// 跳转到指定时间
function jumpToTime(seconds) {
    elements.videoPlayer.currentTime = seconds;
}

// 跳转到章节
function jumpToChapter(index) {
    const ch = state.chapters[index];
    if (ch) {
        jumpToTime(ch.start_ms / 1000);
    }
}

// 章节选择
function onChapterSelect(index) {
    const ch = state.chapters[index];
    if (ch) {
        elements.clipStart.value = ch.start_time;
        elements.clipEnd.value = ch.end_time;
    }
}

// 处理 URL
async function processUrl() {
    const url = elements.urlInput.value.trim();
    if (!url) {
        alert('请输入视频 URL');
        return;
    }

    const formData = new FormData();
    formData.append('url', url);
    formData.append('client_id', state.clientId);

    try {
        const resp = await fetch('/api/process-url', {
            method: 'POST',
            body: formData
        });
        const result = await resp.json();
        if (!result.success) {
            alert(`错误: ${result.error}`);
        }
    } catch (e) {
        alert(`请求失败: ${e.message}`);
    }
}

// 开始翻译
async function startTranslate() {
    if (!state.projectId) {
        alert('请先加载视频');
        return;
    }

    const useAi = elements.translateMode.value === 'ai';

    const formData = new FormData();
    formData.append('project_id', state.projectId);
    formData.append('client_id', state.clientId);
    formData.append('use_ai', useAi);
    if (useAi && state.apiKey) {
        formData.append('api_key', state.apiKey);
    }

    try {
        await fetch('/api/translate', {
            method: 'POST',
            body: formData
        });
    } catch (e) {
        alert(`翻译失败: ${e.message}`);
    }
}

// AI 分析章节
async function analyzeChapters() {
    if (!state.projectId) {
        alert('请先加载视频');
        return;
    }

    const formData = new FormData();
    formData.append('project_id', state.projectId);
    formData.append('client_id', state.clientId);
    if (state.apiKey) {
        formData.append('api_key', state.apiKey);
    }

    showProgress('分析章节中...', 30);

    try {
        await fetch('/api/analyze-chapters', {
            method: 'POST',
            body: formData
        });
    } catch (e) {
        alert(`分析失败: ${e.message}`);
        hideProgress();
    }
}

// 导出剪辑
async function exportClip() {
    if (!state.projectId) {
        alert('请先加载视频');
        return;
    }

    const startTime = parseTime(elements.clipStart.value);
    const endTime = parseTime(elements.clipEnd.value);

    if (startTime >= endTime) {
        alert('结束时间必须大于开始时间');
        return;
    }

    const formData = new FormData();
    formData.append('project_id', state.projectId);
    formData.append('client_id', state.clientId);
    formData.append('start_time', startTime);
    formData.append('end_time', endTime);
    formData.append('burn_subtitle', document.getElementById('optBurnSub').checked);
    formData.append('bilingual', document.getElementById('optBilingual').checked);
    formData.append('add_dubbing', document.getElementById('optDubbing').checked);

    showProgress('导出中...', 10);

    try {
        await fetch('/api/export', {
            method: 'POST',
            body: formData
        });
    } catch (e) {
        alert(`导出失败: ${e.message}`);
        hideProgress();
    }
}

// 播放控制
function togglePlay() {
    if (elements.videoPlayer.paused) {
        elements.videoPlayer.play();
    } else {
        elements.videoPlayer.pause();
    }
}

// 设置剪辑起点
function setClipStart() {
    elements.clipStart.value = formatTime(elements.videoPlayer.currentTime);
}

// 设置剪辑终点
function setClipEnd() {
    elements.clipEnd.value = formatTime(elements.videoPlayer.currentTime);
}

// 设置相关
function showSettings() {
    elements.apiKeyInput.value = state.apiKey;
    elements.settingsModal.classList.add('show');
}

function closeSettings() {
    elements.settingsModal.classList.remove('show');
}

function saveSettings() {
    state.apiKey = elements.apiKeyInput.value.trim();
    localStorage.setItem('apiKey', state.apiKey);
    closeSettings();
}

// 工具函数
function formatTime(seconds) {
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    return `${h.toString().padStart(2, '0')}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

function formatTimeMs(ms) {
    return formatTime(ms / 1000);
}

function parseTime(timeStr) {
    const parts = timeStr.split(':').map(Number);
    if (parts.length === 3) {
        return parts[0] * 3600 + parts[1] * 60 + parts[2];
    }
    return 0;
}

// 视频事件
elements.videoPlayer.addEventListener('timeupdate', () => {
    const current = elements.videoPlayer.currentTime;
    const duration = elements.videoPlayer.duration || 0;

    elements.currentTime.textContent = formatTime(current);
    elements.videoDuration.textContent = `${formatTime(current)} / ${formatTime(duration)}`;
    elements.timeline.value = (current / duration) * 100 || 0;

    // 高亮当前字幕
    const currentMs = current * 1000;
    document.querySelectorAll('.subtitle-item').forEach((item, index) => {
        const sub = state.subtitles[index];
        if (sub && currentMs >= sub.start_ms && currentMs <= sub.end_ms) {
            item.classList.add('active');
            item.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        } else {
            item.classList.remove('active');
        }
    });
});

elements.timeline.addEventListener('input', () => {
    const duration = elements.videoPlayer.duration || 0;
    elements.videoPlayer.currentTime = (elements.timeline.value / 100) * duration;
});

// 文件上传
elements.uploadZone.addEventListener('click', () => {
    elements.fileInput.click();
});

elements.uploadZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    elements.uploadZone.classList.add('dragover');
});

elements.uploadZone.addEventListener('dragleave', () => {
    elements.uploadZone.classList.remove('dragover');
});

elements.uploadZone.addEventListener('drop', (e) => {
    e.preventDefault();
    elements.uploadZone.classList.remove('dragover');
    const file = e.dataTransfer.files[0];
    if (file) uploadFile(file);
});

elements.fileInput.addEventListener('change', () => {
    const file = elements.fileInput.files[0];
    if (file) uploadFile(file);
});

async function uploadFile(file) {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('client_id', state.clientId);

    showProgress('上传中...', 30);

    try {
        const resp = await fetch('/api/upload', {
            method: 'POST',
            body: formData
        });
        const result = await resp.json();
        if (result.success) {
            state.projectId = result.project_id;
            elements.videoPlayer.src = `/projects/${result.project_id}/${file.name}`;
            elements.videoPlaceholder.style.display = 'none';
            elements.videoPlayer.style.display = 'block';
        }
        hideProgress();
    } catch (e) {
        alert(`上传失败: ${e.message}`);
        hideProgress();
    }
}

// 初始化
initWebSocket();
