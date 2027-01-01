/** @odoo-module **/
// Kopierar fältet bredvid knappen. Urklipps-API:t finns bara över https.
document.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-copy-link]');
    if (!button) {
        return;
    }
    const input = button.parentElement.querySelector('input');
    input.select();
    let isCopied = false;
    try {
        await navigator.clipboard.writeText(input.value);
        isCopied = true;
    } catch (error) {
        console.warn('Urklipp saknas, provar execCommand', error);
        isCopied = document.execCommand('copy');
    }
    if (!isCopied) {
        input.classList.remove('visually-hidden');
        input.classList.add('form-control', 'mb-1');
        input.select();
    }
    button.textContent = isCopied ? 'Kopierad' : 'Markera och kopiera länken';
});
