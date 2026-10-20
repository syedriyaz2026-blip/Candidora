// Generate PWA icon SVGs
const fs = require('fs');
const path = require('path');

const sizes = [72, 96, 128, 144, 152, 192, 384, 512];
const iconsDir = path.join(__dirname, 'public', 'icons');

if (!fs.existsSync(iconsDir)) {
  fs.mkdirSync(iconsDir, { recursive: true });
}

function generateIcon(size) {
  const radius = Math.round(size / 4.5);
  const strokeWidth = Math.max(2, Math.round(size / 18));
  const pathOffset = Math.round(size * 0.25);
  const pathLength = Math.round(size * 0.4);
  
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${size} ${size}">
  <rect width="${size}" height="${size}" rx="${Math.round(size / 4.5)}" fill="#155b48"/>
  <path d="M${Math.round(size * 0.25)} ${Math.round(size * 0.65)} ${Math.round(size * 0.5)} ${Math.round(size * 0.25)}l${Math.round(size * 0.25)} ${Math.round(size * 0.4)}M${Math.round(size * 0.375)} ${Math.round(size * 0.58)}h${Math.round(size * 0.25)}" fill="none" stroke="#fff" stroke-width="${Math.max(2, Math.round(size / 18))}" stroke-linecap="round" stroke-linejoin="round"/>
</svg>`;
}

sizes.forEach(size => {
  const svg = generateIcon(size);
  const fileName = `icon-${size}x${size}.svg`;
  fs.writeFileSync(path.join(iconsDir, fileName), svg);
  console.log(`Generated ${fileName}`);
});

console.log('All icons generated successfully!');