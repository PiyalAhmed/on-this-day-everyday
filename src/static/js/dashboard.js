/**
 * Chronous Dashboard JavaScript
 * Additional client-side functionality
 */

// Poll for updates on generating videos
(function() {
    const generatingVideos = document.querySelectorAll('[data-status="generating"]');

    if (generatingVideos.length > 0) {
        // Poll every 5 seconds
        setInterval(async () => {
            try {
                const response = await fetch('/api/videos/today');
                const videos = await response.json();

                // Check if any generating videos have completed
                const stillGenerating = videos.filter(v => v.status === 'generating');

                if (stillGenerating.length < generatingVideos.length) {
                    // A video finished generating, reload the page
                    location.reload();
                }
            } catch (e) {
                console.error('Error polling for updates:', e);
            }
        }, 5000);
    }
})();

// Auto-refresh scheduled upload time display
(function() {
    const scheduledTimeElements = document.querySelectorAll('[data-scheduled-time]');

    scheduledTimeElements.forEach(el => {
        const scheduledTime = new Date(el.dataset.scheduledTime);
        const now = new Date();

        if (scheduledTime > now) {
            // Update countdown every second
            const updateCountdown = () => {
                const diff = scheduledTime - new Date();

                if (diff <= 0) {
                    el.textContent = 'Uploading now...';
                    location.reload();
                    return;
                }

                const hours = Math.floor(diff / 3600000);
                const minutes = Math.floor((diff % 3600000) / 60000);
                const seconds = Math.floor((diff % 60000) / 1000);

                if (hours > 0) {
                    el.textContent = `${hours}h ${minutes}m until upload`;
                } else if (minutes > 0) {
                    el.textContent = `${minutes}m ${seconds}s until upload`;
                } else {
                    el.textContent = `${seconds}s until upload`;
                }
            };

            updateCountdown();
            setInterval(updateCountdown, 1000);
        }
    });
})();

// Video preview on hover
document.querySelectorAll('.video-card video').forEach(video => {
    video.addEventListener('mouseenter', () => {
        video.play().catch(() => {});
    });

    video.addEventListener('mouseleave', () => {
        video.pause();
        video.currentTime = 0;
    });
});

// Keyboard shortcuts
document.addEventListener('keydown', (e) => {
    // G - Generate new video
    if (e.key === 'g' && !e.ctrlKey && !e.metaKey && !isInputFocused()) {
        e.preventDefault();
        generateVideo();
    }

    // S - Sync videos
    if (e.key === 's' && !e.ctrlKey && !e.metaKey && !isInputFocused()) {
        e.preventDefault();
        syncVideos();
    }

    // / - Focus search (if implemented)
    if (e.key === '/' && !isInputFocused()) {
        e.preventDefault();
        const searchInput = document.querySelector('input[type="search"]');
        if (searchInput) searchInput.focus();
    }
});

function isInputFocused() {
    const active = document.activeElement;
    return active.tagName === 'INPUT' ||
           active.tagName === 'TEXTAREA' ||
           active.isContentEditable;
}

// Confirm before leaving with unsaved changes
let hasUnsavedChanges = false;

document.querySelectorAll('input, select, textarea').forEach(el => {
    el.addEventListener('change', () => {
        hasUnsavedChanges = true;
    });
});

window.addEventListener('beforeunload', (e) => {
    if (hasUnsavedChanges) {
        e.preventDefault();
        e.returnValue = '';
    }
});

// Reset unsaved changes flag on form submit
document.querySelectorAll('form').forEach(form => {
    form.addEventListener('submit', () => {
        hasUnsavedChanges = false;
    });
});

// Utility: Format relative time
function formatRelativeTime(date) {
    const now = new Date();
    const diff = now - new Date(date);

    const seconds = Math.floor(diff / 1000);
    const minutes = Math.floor(seconds / 60);
    const hours = Math.floor(minutes / 60);
    const days = Math.floor(hours / 24);

    if (days > 0) return `${days} day${days > 1 ? 's' : ''} ago`;
    if (hours > 0) return `${hours} hour${hours > 1 ? 's' : ''} ago`;
    if (minutes > 0) return `${minutes} minute${minutes > 1 ? 's' : ''} ago`;
    return 'Just now';
}

// Update relative times periodically
(function() {
    const relativeTimeElements = document.querySelectorAll('[data-relative-time]');

    const updateTimes = () => {
        relativeTimeElements.forEach(el => {
            const time = el.dataset.relativeTime;
            el.textContent = formatRelativeTime(time);
        });
    };

    updateTimes();
    setInterval(updateTimes, 60000); // Update every minute
})();

// Export functions for use in templates
window.formatRelativeTime = formatRelativeTime;
