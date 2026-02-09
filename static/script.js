/**
 * FB Ad Analyzer Pro - Frontend Logic
 * ====================================
 * Handles scraping requests, progress polling, and table rendering.
 */

let allAds = [];
let pollingInterval = null;

// === Start Scraping ===
async function startScraping() {
    const keyword = document.getElementById('keyword').value.trim();
    const country = document.getElementById('country').value;
    const limit = parseInt(document.getElementById('limit').value) || 20;
    
    if (!keyword) {
        alert('الرجاء إدخال كلمة البحث');
        return;
    }
    
    // Update UI
    document.getElementById('startBtn').disabled = true;
    document.getElementById('startBtn').textContent = '⏳ جاري السحب...';
    document.getElementById('progressContainer').style.display = 'block';
    document.getElementById('emptyState').style.display = 'none';
    
    try {
        const response = await fetch('/api/scrape', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ keyword, country, limit })
        });
        
        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.error || 'Failed to start scraper');
        }
        
        // Start polling for status
        startPolling();
        
    } catch (error) {
        alert('خطأ: ' + error.message);
        resetUI();
    }
}

// === Status Polling ===
function startPolling() {
    pollingInterval = setInterval(async () => {
        try {
            const response = await fetch('/api/status');
            const status = await response.json();
            
            updateProgress(status);
            
            if (!status.running) {
                stopPolling();
                loadResults();
            }
            
        } catch (error) {
            console.error('Polling error:', error);
        }
    }, 2000);
}

function stopPolling() {
    if (pollingInterval) {
        clearInterval(pollingInterval);
        pollingInterval = null;
    }
}

function updateProgress(status) {
    const percent = status.total > 0 ? (status.current / status.total) * 100 : 0;
    document.getElementById('progressFill').style.width = percent + '%';
    document.getElementById('progressText').textContent = status.message;
}

// === Load Results ===
async function loadResults() {
    try {
        const response = await fetch('/api/results');
        allAds = await response.json();
        
        if (allAds.length > 0) {
            displayAds(allAds);
            updateStats(allAds);
            showResultsUI();
        } else {
            document.getElementById('emptyState').style.display = 'block';
            document.getElementById('emptyState').innerHTML = '<h2>😕 لم يتم العثور على إعلانات</h2><p>جرب كلمة بحث أخرى</p>';
        }
        
    } catch (error) {
        console.error('Load results error:', error);
    }
    
    resetUI();
}

function showResultsUI() {
    document.getElementById('statsContainer').style.display = 'grid';
    document.getElementById('filtersContainer').style.display = 'flex';
    document.getElementById('tableContainer').style.display = 'block';
    document.getElementById('progressContainer').style.display = 'none';
    document.getElementById('emptyState').style.display = 'none';
}

function resetUI() {
    document.getElementById('startBtn').disabled = false;
    document.getElementById('startBtn').textContent = '🚀 ابدأ السحب';
}

// === Display Ads ===
function displayAds(ads) {
    const tbody = document.getElementById('tableBody');
    tbody.innerHTML = '';
    
    ads.forEach((ad, index) => {
        const row = document.createElement('tr');
        
        // High performer highlight
        if (ad.is_high_performer) {
            row.classList.add('high-performer');
        }
        
        // Status badge
        const isActive = ad.status.toLowerCase().includes('active') || ad.status.includes('نشط');
        const statusClass = isActive ? 'active' : 'inactive';
        const statusText = isActive ? 'نشط' : 'غير نشط';
        
        // Media (Carousel Support)
        let mediaHtml = '<span style="color:#ccc">—</span>';
        if (ad.media && ad.media.length > 5) {
            const mediaList = ad.media.split(',').map(m => m.trim()).filter(m => m.length > 0);
            if (mediaList.length > 1) {
                // Multi-media display
                mediaHtml = `
                    <div style="position: relative; display: inline-block;">
                        <a href="${mediaList[0]}" target="_blank">
                            <img src="${mediaList[0]}" class="thumb-img" onerror="this.style.display='none'">
                        </a>
                        <span style="position: absolute; bottom: -5px; right: -5px; background: #1877f2; color: white; border-radius: 50%; width: 20px; height: 20px; font-size: 0.7rem; display: flex; align-items: center; justify-content: center; border: 2px solid #1a1a1a; font-weight: bold;">
                            ${mediaList.length}
                        </span>
                    </div>
                `;
            } else {
                mediaHtml = `<a href="${mediaList[0]}" target="_blank"><img src="${mediaList[0]}" class="thumb-img" onerror="this.style.display='none'"></a>`;
            }
        }
        
        // Platforms
        let platformsHtml = ad.platforms.split(',').map(p => 
            `<span class="platform-tag">${p.trim()}</span>`
        ).join('');
        
        // High performer badge
        const fireBadge = ad.is_high_performer ? '<span class="fire-badge">🔥 ناجح</span>' : '';
        
        row.innerHTML = `
            <td>${index + 1}</td>
            <td>
                ${fireBadge}
                <a href="${ad.page_url}" target="_blank" class="page-link">${ad.page}</a><br>
                <span class="sub-text">ID: ${ad.ad_id}</span>
            </td>
            <td>
                <div class="headline">${ad.headline}</div>
                <span class="status-badge ${statusClass}">${statusText}</span>
            </td>
            <td>
                <div class="creative-box" title="${ad.creative}">${ad.creative.substring(0, 120)}...</div>
            </td>
            <td style="text-align:center;">${mediaHtml}</td>
            <td><div class="platform-tags">${platformsHtml}</div></td>
            <td><span class="cta-badge">${ad.cta}</span></td>
            <td>
                <div style="font-size:0.85rem;">${ad.launch_date.split('·')[0]}</div>
                <div class="sub-text"><strong>${ad.duration}</strong> يوم</div>
            </td>
            <td style="font-size:0.85rem; color: #6610f2;">${ad.impressions}</td>
            <td>
                <a href="/ad/${ad.ad_id}" class="action-btn">📊 التفاصيل</a>
            </td>
        `;
        
        tbody.appendChild(row);
    });
}

// === Update Stats ===
function updateStats(ads) {
    document.getElementById('totalAds').textContent = ads.length;
    document.getElementById('highPerformers').textContent = ads.filter(a => a.is_high_performer).length;
    document.getElementById('activeAds').textContent = ads.filter(a => 
        a.status.toLowerCase().includes('active') || a.status.includes('نشط')
    ).length;
    
    const uniquePages = new Set(ads.map(a => a.page)).size;
    document.getElementById('uniquePages').textContent = uniquePages;
}

// === Filters ===
function applyFilters() {
    const searchTerm = document.getElementById('searchInput').value.toLowerCase();
    const statusFilter = document.getElementById('statusFilter').value;
    const performerFilter = document.getElementById('performerFilter').value;
    
    let filtered = allAds;
    
    // Search
    if (searchTerm) {
        filtered = filtered.filter(ad => 
            ad.page.toLowerCase().includes(searchTerm) ||
            ad.headline.toLowerCase().includes(searchTerm) ||
            ad.creative.toLowerCase().includes(searchTerm)
        );
    }
    
    // Status filter
    if (statusFilter === 'active') {
        filtered = filtered.filter(ad => 
            ad.status.toLowerCase().includes('active') || ad.status.includes('نشط')
        );
    } else if (statusFilter === 'inactive') {
        filtered = filtered.filter(ad => 
            ad.status.toLowerCase().includes('inactive') || ad.status.includes('غير نشط')
        );
    }
    
    // Performance filter
    if (performerFilter === 'high') {
        filtered = filtered.filter(ad => ad.is_high_performer);
    }
    
    displayAds(filtered);
}

// === Initialization ===
document.addEventListener('DOMContentLoaded', () => {
    // Check if scraper is running
    fetch('/api/status')
        .then(res => res.json())
        .then(status => {
            if (status.running) {
                // Resume showing progress
                document.getElementById('startBtn').disabled = true;
                document.getElementById('startBtn').textContent = '⏳ جاري السحب...';
                document.getElementById('progressContainer').style.display = 'block';
                document.getElementById('emptyState').style.display = 'none';
                startPolling();
            } else {
                // Load existing results (from memory or CSV)
                loadResults();
            }
        })
        .catch(error => console.error('Init error:', error));
});
