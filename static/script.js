document.addEventListener('DOMContentLoaded', function() {
    const barcodeInput = document.getElementById('barcode');
    if (barcodeInput) {
        barcodeInput.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                const barcode = this.value.trim();
                if (barcode === '') return;

                fetch('/add_item', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ barcode: barcode })
                })
                .then(response => response.json())
                .then(data => {
                    if (data.error) {
                        document.getElementById('message').innerText = '❌ ' + data.error;
                    } else {
                        document.getElementById('message').innerText = '✅ Item added';
                        location.reload();
                    }
                    barcodeInput.value = '';
                    barcodeInput.focus();
                });
            }
        });
    }

    document.body.addEventListener('click', function(e) {
        if (e.target.classList.contains('remove-btn')) {
            const barcode = e.target.dataset.barcode;
            fetch('/remove_item', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ barcode: barcode })
            })
            .then(() => location.reload());
        }
    });
});