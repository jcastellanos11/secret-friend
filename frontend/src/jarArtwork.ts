export const jarImage = "/assets/jar/empty-jar.png";
export const jarWidth = 1261;
export const jarHeight = 1247;

// Percentage centers within the glass, clear of the ribbon.
export const jarSlots = [
  [49, 83], [36, 83], [62, 83],
  [43, 71], [56, 71], [30, 71], [69, 71],
  [42, 59], [55, 59], [68, 59], [29, 59],
  [42, 47], [30, 47], [54, 47],
];

// These bands fit inside the glass, including below the tag and above the rounded base.
const glassBands = [
  {left: .32, right: .68, top: .83, bottom: .89},
  {left: .245, right: .745, top: .52, bottom: .83},
  {left: .28, right: .53, top: .38, bottom: .52},
];

export function layoutJarGifts(count: number, width: number, height: number) {
  if (count <= jarSlots.length) {
    return {
      size: width * .077,
      cell: width * .115,
      positions: jarSlots.slice(0, count).map(([x, y]) => [width * x / 100, height * y / 100]),
    };
  }

  // Find the largest square cell that fits every gift across the safe bands.
  const bands = glassBands.map(({left, right, top, bottom}) => ({
    left: width * left, width: width * (right - left),
    bottom: height * bottom, height: height * (bottom - top),
  }));
  let pitch = width * .095;
  const capacity = (cell: number) => bands.reduce((total, band) =>
    total + Math.floor(band.width / cell) * Math.floor(band.height / cell), 0);
  while (capacity(pitch) < count) pitch *= .97;

  const positions: number[][] = [];
  for (const band of bands) {
    const columns = Math.floor(band.width / pitch);
    const rows = Math.floor(band.height / pitch);
    for (let row = 0; row < rows && positions.length < count; row++) {
      const items = Math.min(columns, count - positions.length);
      for (let item = 0; item < items; item++) {
        positions.push([
          band.left + band.width / 2 + (item - (items - 1) / 2) * pitch,
          band.bottom - (row + .5) * pitch,
        ]);
      }
    }
  }
  return {size: pitch * .68, cell: pitch, positions};
}
