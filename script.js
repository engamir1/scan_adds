let allAds = [];

function loadFile() {
    const fileInput = document.getElementById('csvFile');
    const file = fileInput.files[0];
    
    if (!file) {
        alert("الرجاء اختيار ملف CSV أولاً.");
        return;
    }

    Papa.parse(file, {
        complete: function(results) {
            const rawData = results.data;
            if (rawData.length > 1) {
                // Determine startIndex: if first cell contains "Page" or "الصفحة" => Header row is 0
                // Python CSV Header: ["Page", "Page URL", "Link", "Headline", "Creative", "Media", "Reactions", "Status", "Launch Date", "Duration", "Ad ID", "Platforms", "CTA"]
                
                let startIndex = 0;
                if (rawData[0][0] && (rawData[0][0].includes("Page") || rawData[0][0].includes("الصفحة"))) {
                    startIndex = 1;
                }
                
                allAds = rawData.slice(startIndex).filter(row => row.length > 3);
                displayAds(allAds);
                updateLayoutCount(allAds.length);
            }
        },
        header: false,
        skipEmptyLines: true,
        encoding: "UTF-8"
    });
}

function displayAds(ads) {
    const tbody = document.getElementById('tableBody');
    tbody.innerHTML = '';

    ads.forEach((ad, index) => {
        const row = document.createElement('tr');
        
        // --- Mapping Data (Explicit 13 Points) ---
        // 0: Page Name, 1: Page URL
        // 2: Link
        // 3: Headline
        // 4: Creative
        // 5: Media
        // 6: Reactions
        // 7: Status
        // 8: Launch Date, 9: Duration
        // 10: Ad ID
        // 11: Platforms
        // 12: CTA

        const pageName = ad[0] || "Unknown";
        const pageUrl = ad[1] || "#";
        const adLink = ad[2] || "#";
        const headline = ad[3] || "-";
        const creative = ad[4] || "";
        const mediaUrl = ad[5] || "";
        const reactions = ad[6] || "0";
        const status = ad[7] || "Active";
        const launchDate = ad[8] || "-";
        const duration = ad[9] || "0";
        const adId = ad[10] || "-";
        const platforms = (ad[11] || "Facebook").split(',').map(p => p.trim()).join(', ');
        const cta = ad[12] || "-";
        const impressions = ad[13] || "N/A";

        // --- Formatting ---
        
        // Status Color
        const statusColor = (status.includes("Active") || status.includes("نشط")) ? "green" : "red";
        
        // Media
        let mediaHtml = '<span style="color:#ccc">No Media</span>';
        if (mediaUrl.length > 5) {
            if (mediaUrl.includes('video') || mediaUrl.includes('.mp4')) {
                mediaHtml = `<a href="${mediaUrl}" target="_blank">🎬 فيديو</a>`;
            } else {
                mediaHtml = `<a href="${mediaUrl}" target="_blank"><img src="${mediaUrl}" class="thumb-img"></a>`;
            }
        }

        // Platform Icons (Text Fallback)
        let platIcons = platforms;
        if(platforms.includes("Facebook")) platIcons = platforms.replace("Facebook", "📘 FB");
        if(platforms.includes("Instagram")) platIcons = platIcons.replace("Instagram", "📷 IG");

        row.innerHTML = `
            <td>${index + 1}</td>
            
            <!-- 1. Page Info -->
            <td>
                <a href="${pageUrl}" target="_blank" class="page-link">${pageName}</a><br>
                <span class="sub-text">ID: ${adId}</span>
            </td>

            <!-- 2. Main Details -->
            <td>
                <div class="headline">${headline}</div>
                <div class="status-dot ${statusColor}">● ${status}</div>
            </td>

            <!-- 3. Creative -->
            <td>
                <div class="creative-box" title="${creative}">${creative.substring(0, 80)}...</div>
            </td>

            <!-- 4. Media -->
            <td style="text-align:center;">${mediaHtml}</td>

            <!-- 5. Reactions -->
            <td style="font-weight:bold; color:#E0245E;">👍 ${reactions}</td>

            <!-- 6. Platforms -->
            <td style="font-size:0.85rem;">${platIcons}</td>

            <!-- 7. CTA -->
            <td><span class="cta-badge">${cta}</span></td>

            <!-- 8. Dates -->
            <td>
                <div style="font-size:0.85rem;">${launchDate}</div>
                <div class="sub-text">${duration} يوم</div>
            </td>
            
            <!-- 9. Impressions (New) -->
            <td style="font-size:0.85rem; color: #6610f2; font-weight:bold;">
                ${impressions}
            </td>

            <!-- 10. Link -->
            <td>
                <a href="${adLink}" target="_blank" class="action-btn">🔗 عرض</a>
            </td>
        `;

        tbody.appendChild(row);
    });
}

function updateLayoutCount(count) {
    document.getElementById('countDisplay').innerText = `إجمالي: ${count} إعلان`;
}

function applyFilters() {
    const term = document.getElementById('searchInput').value.toLowerCase();
    const filtered = allAds.filter(ad => {
        return (ad[0] || "").toLowerCase().includes(term) || 
               (ad[3] || "").toLowerCase().includes(term) ||
               (ad[4] || "").toLowerCase().includes(term);
    });
    displayAds(filtered);
    updateLayoutCount(filtered.length);
}

function exportVisible() {
    alert("التصدير متاح من ملف الـ CSV الأصلي مباشرة. هذه الميزة للعرض فقط.");
}
