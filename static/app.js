// Shared helpers for all pages

const API = {
    async get(path) {
        const res = await fetch(path);
        if (res.status === 307 || res.redirected) {
            window.location.href = '/';
            return null;
        }
        return res.json();
    },
    async post(path, body) {
        const res = await fetch(path, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        if (res.status === 307 || res.redirected) {
            window.location.href = '/';
            return null;
        }
        return res.json();
    },
    async patch(path, body) {
        const res = await fetch(path, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        return res.json();
    },
    async put(path, body) {
        const res = await fetch(path, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        return res.json();
    },
    async del(path) {
        const res = await fetch(path, { method: 'DELETE' });
        return res.json();
    },
};

async function logout() {
    await fetch('/api/logout', { method: 'POST' });
    window.location.href = '/';
}

function createSSE(onEvent) {
    // Try SSE first
    try {
        const es = new EventSource('/api/orders/stream');
        es.addEventListener('new_order', (e) => onEvent('new_order', JSON.parse(e.data)));
        es.addEventListener('status_update', (e) => onEvent('status_update', JSON.parse(e.data)));
        es.addEventListener('order_closed', (e) => onEvent('order_closed', JSON.parse(e.data)));
        es.onerror = () => {
            es.close();
            // Fallback to polling
            startPolling(onEvent);
        };
    } catch(e) {
        startPolling(onEvent);
    }

    // Also start polling as backup (every 5 seconds)
    startPolling(onEvent);
}

let pollInterval = null;

function startPolling(onEvent) {
    if (pollInterval) return; // Already polling

    // Store previous orders state
    let prevOrders = {};

    pollInterval = setInterval(async () => {
        try {
            const orders = await API.get('/api/orders');

            for (const o of orders) {
                const prev = prevOrders[o.id];

                // New order detected
                if (!prev) {
                    onEvent('new_order', { order_id: o.id, table: o.table_number });
                }
                // Status changed
                else if (prev.status !== o.status) {
                    onEvent('status_update', { order_id: o.id, status: o.status });
                }
            }

            // Update stored state
            prevOrders = {};
            for (const o of orders) {
                prevOrders[o.id] = { status: o.status };
            }
        } catch(e) {}
    }, 5000); // Poll every 5 seconds
}

function statusBadge(status) {
    const labels = {
        pending: 'Pending',
        in_progress: 'In Progress',
        ready: 'Ready',
        paid: 'Paid',
    };
    return `<span class="badge badge-${status}">${labels[status] || status}</span>`;
}

function formatTime(iso) {
    const d = new Date(iso);
    const options = { timeZone: 'Asia/Tehran', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false };
    const date = d.toLocaleDateString('en-US', { timeZone: 'Asia/Tehran', month: 'short', day: 'numeric' });
    const time = d.toLocaleTimeString('en-US', { timeZone: 'Asia/Tehran', hour: '2-digit', minute: '2-digit', hour12: false });
    return `${date} ${time}`;
}

function formatCurrency(amount) {
    return amount.toFixed(0) + ' T';
}

// --- Push Notifications ---
function requestNotificationPermission() {
    if ('Notification' in window && Notification.permission === 'default') {
        Notification.requestPermission();
    }
}

// Different sounds for different events - LOUD for busy cafe
const SOUNDS = {
    new_order: { freq: 880, duration: 150, repeat: 3, vibrate: [100, 50, 100, 50, 100] },
    order_ready: { freq: 1100, duration: 250, repeat: 2, vibrate: [200, 100, 200] },
    order_paid: { freq: 660, duration: 200, repeat: 3, vibrate: [100, 50, 100, 50, 100, 50, 100] },
    low_stock: { freq: 440, duration: 400, repeat: 3, vibrate: [300, 100, 300, 100, 300] },
    alert: { freq: 1000, duration: 200, repeat: 3, vibrate: [150, 50, 150, 50, 150] },
};

function vibrate(pattern) {
    if ('vibrate' in navigator) {
        navigator.vibrate(pattern);
    }
}

function playSound(type) {
    try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const config = SOUNDS[type] || SOUNDS.alert;
        let delay = 0;

        // Vibrate device (works on mobile)
        if (config.vibrate) {
            vibrate(config.vibrate);
        }

        for (let i = 0; i < config.repeat; i++) {
            setTimeout(() => {
                // Main tone
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.frequency.value = config.freq;
                osc.type = 'sine';
                gain.gain.value = 0.9; // LOUD!
                osc.start(ctx.currentTime);
                gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + config.duration / 1000);
                osc.stop(ctx.currentTime + config.duration / 1000);

                // Harmonic overtone for richer sound
                const osc2 = ctx.createOscillator();
                const gain2 = ctx.createGain();
                osc2.connect(gain2);
                gain2.connect(ctx.destination);
                osc2.frequency.value = config.freq * 1.5;
                osc2.type = 'sine';
                gain2.gain.value = 0.3;
                osc2.start(ctx.currentTime);
                gain2.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + config.duration / 1000);
                osc2.stop(ctx.currentTime + config.duration / 1000);
            }, delay);
            delay += config.duration + 80;
        }
        setTimeout(() => ctx.close(), delay + 500);
    } catch(e) {}
}

function sendNotification(title, body, tag, soundType) {
    // Play sound locally
    playSound(soundType || 'alert');

    // Show toast
    showToast(title, body, soundType);

    // Send notification via service worker (works on mobile)
    if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
        navigator.serviceWorker.controller.postMessage({
            type: 'notification',
            title: title,
            body: body,
            tag: tag || 'cafe-notification'
        });
    }

    // Also try direct Notification API (works on desktop)
    if ('Notification' in window && Notification.permission === 'granted') {
        try {
            new Notification(title, {
                body: body,
                icon: '/static/icon.svg',
                badge: '/static/icon.svg',
                tag: tag || 'cafe-notification',
                requireInteraction: true,
            });
        } catch(e) {
            // Fallback: try via service worker registration
            if ('serviceWorker' in navigator) {
                navigator.serviceWorker.ready.then((reg) => {
                    reg.showNotification(title, {
                        body: body,
                        icon: '/static/icon.svg',
                        badge: '/static/icon.svg',
                        tag: tag || 'cafe-notification',
                        requireInteraction: true,
                    });
                });
            }
        }
    }
}

// --- Toast Notifications ---
function showToast(title, body, type) {
    const colors = {
        new_order: 'var(--orange)',
        order_ready: 'var(--green)',
        order_paid: 'var(--blue)',
        low_stock: '#E53935',
        alert: 'var(--brown)',
    };
    const icons = {
        new_order: '🆕',
        order_ready: '✅',
        order_paid: '💰',
        low_stock: '⚠️',
        alert: '🔔',
    };

    const toast = document.createElement('div');
    toast.className = 'toast-notification';
    toast.style.borderLeftColor = colors[type] || colors.alert;
    toast.innerHTML = `
        <div class="toast-icon">${icons[type] || '🔔'}</div>
        <div class="toast-content">
            <div class="toast-title">${title}</div>
            <div class="toast-body">${body}</div>
        </div>
        <button class="toast-close" onclick="this.parentElement.remove()">×</button>
    `;
    document.body.appendChild(toast);

    // Auto-remove after 5 seconds
    setTimeout(() => {
        if (toast.parentElement) {
            toast.style.animation = 'slideOut 0.3s forwards';
            setTimeout(() => toast.remove(), 300);
        }
    }, 5000);
}

// --- Table Status ---
function tableStatusColor(status) {
    const colors = { free: 'var(--green)', pending: 'var(--yellow)', in_progress: 'var(--blue)', ready: 'var(--orange)' };
    return colors[status] || 'var(--gray)';
}

function tableStatusLabel(status) {
    const labels = { free: 'Free', pending: 'Pending', in_progress: 'Cooking', ready: 'Ready' };
    return labels[status] || status;
}

let currentTablesData = [];

function renderTables(containerId, options = {}) {
    const { showDelete = false, onDelete = null, canClose = false } = options;
    return async function() {
        const tables = await API.get('/api/tables');
        currentTablesData = tables;
        const el = document.getElementById(containerId);
        const outdoor = tables.filter(t => t.area === 'Outdoor');
        const indoor = tables.filter(t => t.area === 'Indoor');

        let html = '<div class="tables-section">';
        html += '<div class="category-title">Outdoor Tables</div>';
        html += '<div class="tables-grid">';
        for (const t of outdoor) {
            html += renderTableCard(t, showDelete, onDelete, canClose);
        }
        html += '</div></div>';

        html += '<div class="tables-section">';
        html += '<div class="category-title">Indoor Tables</div>';
        html += '<div class="tables-grid">';
        for (const t of indoor) {
            html += renderTableCard(t, showDelete, onDelete, canClose);
        }
        html += '</div></div>';

        el.innerHTML = html;
    };
}

function renderTableCard(t, showDelete, onDelete, canClose) {
    const clickable = t.order_count > 0 ? `onclick="showTableDetail('${t.table}', {canClose: ${canClose}})"` : '';
    const cursor = t.order_count > 0 ? 'cursor:pointer;' : '';
    return `
        <div class="table-card" style="border-left: 4px solid ${tableStatusColor(t.status)};${cursor}" ${clickable}>
            <div class="table-number">${t.table}</div>
            <div class="table-status" style="color:${tableStatusColor(t.status)}">${tableStatusLabel(t.status)}</div>
            ${t.order_count > 0 ? `<div class="table-orders">${t.order_count} order${t.order_count > 1 ? 's' : ''}</div>` : ''}
        </div>
    `;
}

function showTableDetail(tableNum, options = {}) {
    const { canClose = false } = options;
    const table = currentTablesData.find(t => t.table === tableNum);
    if (!table || table.orders.length === 0) return;

    let itemsHtml = '';
    for (const order of table.orders) {
        itemsHtml += `<div class="table-detail-order">`;
        itemsHtml += `<div style="display:flex;justify-content:space-between;margin-bottom:0.5rem;">`;
        itemsHtml += `<span>${statusBadge(order.status)}</span>`;
        itemsHtml += `<span style="color:var(--gray);font-size:0.85rem;">${formatTime(order.created_at)}</span>`;
        itemsHtml += `</div>`;
        for (const item of order.items) {
            itemsHtml += `<div class="table-detail-item"><span>${item.name} x${item.quantity}</span><span>${formatCurrency(item.price * item.quantity)}</span></div>`;
        }
        if (order.notes) itemsHtml += `<div style="font-size:0.8rem;color:var(--brown-light);margin-top:0.3rem;">Note: ${order.notes}</div>`;
        itemsHtml += `<div class="table-detail-total">Order Total: ${formatCurrency(order.total)}</div>`;
        if (canClose) {
            itemsHtml += `<div style="display:flex;gap:0.5rem;margin-top:0.75rem;flex-wrap:wrap;">`;
            itemsHtml += `<button class="btn btn-blue btn-sm" style="flex:1;" onclick="printReceipt(${JSON.stringify(order).replace(/"/g, '&quot;')})">Print</button>`;
            if (order.status === 'pending' || order.status === 'in_progress') {
                itemsHtml += `<button class="btn btn-gray btn-sm" style="flex:1;" onclick="editOrderFromTable(${order.id})">Edit</button>`;
            }
            if (order.status === 'ready') {
                itemsHtml += `<button class="btn btn-success btn-sm" style="flex:1;" onclick="closeOrderFromTable(${order.id})">Finish & Close</button>`;
            }
            itemsHtml += `</div>`;
        }
        itemsHtml += `</div>`;
    }

    const modal = document.createElement('div');
    modal.className = 'modal';
    modal.innerHTML = `
        <div class="modal-content" style="max-width:420px;">
            <h2>Table ${tableNum}</h2>
            <div style="text-align:left;">${itemsHtml}</div>
            <div style="margin-top:1.5rem;">
                <button class="btn btn-gray" style="width:100%;" onclick="this.closest('.modal').remove()">Close</button>
            </div>
        </div>
    `;
    modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
    document.body.appendChild(modal);
}

async function closeOrderFromTable(orderId) {
    if (!confirm('Close this order? Customer will pay at cashier.')) return;
    const res = await API.post(`/api/orders/${orderId}/close`, { closed_by: 'waiter' });
    if (res.ok) {
        document.querySelector('.modal')?.remove();
        if (typeof loadTables === 'function') loadTables();
    } else {
        alert('Error: ' + (res.detail || 'Could not close order'));
    }
}

async function deleteOrderFromTable(orderId) {
    if (!confirm('Cancel this order?')) return;
    await API.del(`/api/orders/${orderId}`);
    document.querySelector('.modal')?.remove();
    if (typeof loadTables === 'function') loadTables();
}

// --- Edit Order ---
async function editOrderFromTable(orderId) {
    const table = currentTablesData.find(t => t.orders.some(o => o.id === orderId));
    if (!table) return;
    const order = table.orders.find(o => o.id === orderId);
    if (!order) return;

    // Fetch full menu
    const menu = await API.get('/api/menu');

    let editCart = {};
    for (const item of order.items) {
        const menuItem = menu.find(m => m.name === item.name);
        if (menuItem) editCart[menuItem.id] = item.quantity;
    }

    const modal = document.createElement('div');
    modal.className = 'modal';
    modal.id = 'editOrderModal';

    const renderEditContent = () => {
        const items = Object.entries(editCart);
        let total = 0;
        let itemsHtml = '';
        for (const [id, qty] of items) {
            const item = menu.find(m => m.id == id);
            if (!item) continue;
            const sub = item.price * qty;
            total += sub;
            itemsHtml += `
                <div class="menu-price-row">
                    <div style="flex:1;">
                        <strong>${item.name}</strong>
                        <div style="font-size:0.8rem;color:var(--brown-light);">${formatCurrency(item.price)} each</div>
                    </div>
                    <div class="qty-controls">
                        <button class="qty-btn" onclick="event.stopPropagation();editChangeQty(${item.id}, -1)">-</button>
                        <span class="qty-value">${qty}</span>
                        <button class="qty-btn" onclick="event.stopPropagation();editChangeQty(${item.id}, 1)">+</button>
                    </div>
                </div>
            `;
        }

        modal.innerHTML = `
            <div class="modal-content" style="max-width:420px;max-height:80vh;overflow-y:auto;">
                <h2>Edit Order #${orderId}</h2>
                <div style="margin-bottom:1rem;">
                    <input type="text" id="editNotes" value="${order.notes || ''}" placeholder="Notes..." style="width:100%;padding:0.5rem;border:2px solid #D7CCC8;border-radius:8px;">
                </div>
                <div id="editItemsList">${itemsHtml || '<div style="text-align:center;color:var(--gray);padding:1rem;">No items</div>'}</div>
                <div style="font-weight:700;text-align:right;margin:0.75rem 0;">Total: ${formatCurrency(total)}</div>
                <div class="pin-actions">
                    <button class="btn btn-gray" onclick="document.getElementById('editOrderModal').remove()">Cancel</button>
                    <button class="btn btn-primary" onclick="saveEditOrder(${orderId})">Save Changes</button>
                </div>
            </div>
        `;
        modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
    };

    window.editChangeQty = (id, delta) => {
        const current = editCart[id] || 0;
        const newQty = current + delta;
        if (newQty <= 0) delete editCart[id];
        else editCart[id] = Math.min(newQty, 9);
        renderEditContent();
    };

    window.saveEditOrder = async (orderId) => {
        const items = Object.entries(editCart).map(([id, qty]) => ({ menu_item_id: parseInt(id), quantity: qty }));
        if (items.length === 0) return alert('Order must have at least one item');
        const notes = document.getElementById('editNotes').value.trim();
        const res = await API.put(`/api/orders/${orderId}`, { items, notes });
        if (res.ok) {
            modal.remove();
            if (typeof loadTables === 'function') loadTables();
        } else {
            alert('Error: ' + (res.detail || 'Could not update order'));
        }
    };

    renderEditContent();
    document.body.appendChild(modal);
}

// --- Receipt Printing ---
function printReceipt(order, options = {}) {
    const { showPayment = false, total = 0, paymentMethod = 'Cash' } = options;
    const now = new Date();
    const dateStr = now.toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' });
    const timeStr = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    let itemsHtml = '';
    let subtotal = 0;
    for (const item of order.items) {
        const lineTotal = item.price * item.quantity;
        subtotal += lineTotal;
        itemsHtml += `
            <div class="receipt-line">
                <span>${item.quantity}x ${item.name}</span>
                <span>${formatCurrency(lineTotal)}</span>
            </div>
        `;
    }

    const receiptHtml = `
        <!DOCTYPE html>
        <html>
        <head>
            <title>Receipt</title>
            <style>
                * { margin: 0; padding: 0; box-sizing: border-box; }
                body {
                    font-family: 'Courier New', Courier, monospace;
                    width: 80mm;
                    padding: 5mm;
                    font-size: 12px;
                    color: #000;
                    background: #fff;
                }
                .receipt-header {
                    text-align: center;
                    border-bottom: 2px dashed #000;
                    padding-bottom: 8px;
                    margin-bottom: 8px;
                }
                .receipt-header h2 {
                    font-size: 16px;
                    margin-bottom: 2px;
                }
                .receipt-header p {
                    font-size: 10px;
                    color: #555;
                }
                .receipt-info {
                    display: flex;
                    justify-content: space-between;
                    font-size: 10px;
                    margin-bottom: 8px;
                    color: #333;
                }
                .receipt-line {
                    display: flex;
                    justify-content: space-between;
                    padding: 2px 0;
                    font-size: 11px;
                }
                .receipt-divider {
                    border-top: 1px dashed #000;
                    margin: 8px 0;
                }
                .receipt-total {
                    display: flex;
                    justify-content: space-between;
                    font-size: 14px;
                    font-weight: bold;
                    padding: 4px 0;
                }
                .receipt-footer {
                    text-align: center;
                    margin-top: 10px;
                    padding-top: 8px;
                    border-top: 2px dashed #000;
                    font-size: 10px;
                    color: #555;
                }
                .receipt-notes {
                    font-size: 10px;
                    color: #555;
                    margin-top: 4px;
                    font-style: italic;
                }
                @media print {
                    body { width: 80mm; padding: 3mm; }
                }
            </style>
        </head>
        <body>
            <div class="receipt-header">
                <h2>☕ CAFE</h2>
                <p>rira.leroi.lol</p>
            </div>
            <div class="receipt-info">
                <span>Table: ${order.table_number}</span>
                <span>Order #${order.id}</span>
            </div>
            <div class="receipt-info">
                <span>${dateStr}</span>
                <span>${timeStr}</span>
            </div>
            <div class="receipt-divider"></div>
            ${itemsHtml}
            <div class="receipt-divider"></div>
            ${order.notes ? `<div class="receipt-notes">Note: ${order.notes}</div><div class="receipt-divider"></div>` : ''}
            <div class="receipt-total">
                <span>TOTAL</span>
                <span>${formatCurrency(subtotal)}</span>
            </div>
            ${showPayment ? `
            <div class="receipt-divider"></div>
            <div class="receipt-line">
                <span>Payment:</span>
                <span>${paymentMethod}</span>
            </div>
            <div class="receipt-line">
                <span>Amount:</span>
                <span>${formatCurrency(total)}</span>
            </div>
            <div class="receipt-line">
                <span>Change:</span>
                <span>${formatCurrency(total - subtotal)}</span>
            </div>
            ` : ''}
            <div class="receipt-footer">
                <p>Thank you for your visit!</p>
                <p>Have a great day ☀️</p>
            </div>
            <script>window.onload = () => { window.print(); }</script>
        </body>
        </html>
    `;

    const printWindow = window.open('', '_blank', 'width=300,height=600');
    printWindow.document.write(receiptHtml);
    printWindow.document.close();
}
