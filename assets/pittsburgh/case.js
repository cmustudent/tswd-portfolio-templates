'use strict';
const imageDialog = document.getElementById('image-dialog');
if (imageDialog && typeof imageDialog.showModal === 'function') {
  document.querySelectorAll('[data-zoom]').forEach(link => {
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const image = imageDialog.querySelector('img');
      image.src = link.href;
      image.alt = link.querySelector('img').alt;
      imageDialog.querySelector('a').href = link.href;
      imageDialog.showModal();
    });
  });
  imageDialog.querySelector('button').addEventListener('click', () => imageDialog.close());
  imageDialog.addEventListener('click', event => {
    if (event.target === imageDialog) {
      const rect = imageDialog.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) imageDialog.close();
    }
  });
}
const embedDetails = document.querySelector('.tableau-embed');
embedDetails?.addEventListener('toggle', () => {
  const container = document.getElementById('tableau-container');
  if (!embedDetails.open || container.querySelector('iframe')) return;
  const iframe = document.createElement('iframe');
  iframe.src = container.dataset.src;
  iframe.title = 'Pittsburgh air quality: interactive June 2023 Tableau dashboard';
  iframe.loading = 'lazy';
  iframe.allowFullscreen = true;
  container.appendChild(iframe);
});
