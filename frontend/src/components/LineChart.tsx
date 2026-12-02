import {useEffect, useMemo, useRef, useState} from 'react';
import {cents, shortDate} from '../lib/format';

export type LineChartPoint = {date: string; values: (number | null)[]};

type LineChartProps = {
  points: LineChartPoint[];
  seriesNames: string[];
  ariaLabel: string;
  dashedSeries?: number[];
  valueFormatter?: (value: number | null) => string;
};

function axisCents(value: number): string {
  const dollars = value / 100;
  const absolute = Math.abs(dollars);
  const digits = absolute >= 100 ? 0 : absolute >= 10 ? 1 : 2;
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(dollars);
}

export function LineChart({points, seriesNames, ariaLabel, dashedSeries = [], valueFormatter = cents}: LineChartProps) {
  const frameRef = useRef<HTMLElement | null>(null);
  const [frameWidth, setFrameWidth] = useState(720);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);

  useEffect(() => {
    const element = frameRef.current;
    if (!element) return;
    const updateWidth = () => {
      const nextWidth = Math.floor(element.getBoundingClientRect().width);
      if (nextWidth > 0) {
        setFrameWidth(currentWidth => (Math.abs(currentWidth - nextWidth) > 1 ? nextWidth : currentWidth));
      }
    };
    updateWidth();
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', updateWidth);
      return () => window.removeEventListener('resize', updateWidth);
    }
    const observer = new ResizeObserver(updateWidth);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const width = Math.max(280, frameWidth);
  const compact = width < 520;
  const height = compact ? 220 : 280;
  const margin = compact ? {top: 16, right: 10, bottom: 30, left: 54} : {top: 18, right: 14, bottom: 34, left: 66};
  const innerWidth = width - margin.left - margin.right;
  const innerHeight = height - margin.top - margin.bottom;

  const model = useMemo(() => {
    const values = points.flatMap(point => point.values.filter((value): value is number => value !== null));
    if (!points.length || !values.length) return null;
    let min = Math.min(...values);
    let max = Math.max(...values);
    if (min === max) {
      const pad = Math.max(100, Math.abs(min) * 0.02);
      min -= pad;
      max += pad;
    } else {
      const pad = (max - min) * 0.06;
      min -= pad;
      max += pad;
    }
    const x = (index: number) =>
      margin.left + (points.length === 1 ? innerWidth / 2 : (index / (points.length - 1)) * innerWidth);
    const y = (value: number) => margin.top + (1 - (value - min) / (max - min)) * innerHeight;
    const paths = seriesNames.map((_, seriesIndex) => {
      if (points.length === 1) return '';
      let path = '';
      let open = false;
      points.forEach((point, index) => {
        const value = point.values[seriesIndex];
        if (value === null) {
          open = false;
          return;
        }
        path += `${open ? 'L' : 'M'}${x(index).toFixed(2)} ${y(value).toFixed(2)}`;
        open = true;
      });
      return path;
    });
    const tickCount = compact ? 4 : 5;
    const ticks = Array.from({length: tickCount}, (_, index) => {
      const ratio = index / (tickCount - 1);
      return {y: margin.top + ratio * innerHeight, value: max - ratio * (max - min)};
    });
    return {min, max, x, y, paths, ticks};
  }, [compact, innerHeight, innerWidth, margin.left, margin.top, points, seriesNames]);

  if (!model) {
    return (
      <div className="chart-empty" role="status">
        No chart data is available.
      </div>
    );
  }

  const seriesOrder = seriesNames
    .map((_, index) => index)
    .sort((a, b) => Number(!dashedSeries.includes(a)) - Number(!dashedSeries.includes(b)));
  const hoverPoint = hoverIndex === null ? null : points[hoverIndex];
  const middleIndex = Math.floor((points.length - 1) / 2);
  const labelIndexes = [...new Set(compact ? [0, points.length - 1] : [0, middleIndex, points.length - 1])].filter(
    index => index >= 0,
  );
  const hoverTextX = hoverIndex === null ? margin.left : Math.min(width - 172, Math.max(margin.left + 4, model.x(hoverIndex) + 8));

  function updateHover(clientX: number, currentTarget: SVGSVGElement) {
    const rect = currentTarget.getBoundingClientRect();
    const ratio = (clientX - rect.left) / rect.width;
    const xPixels = ratio * width;
    const raw = ((xPixels - margin.left) / innerWidth) * (points.length - 1);
    setHoverIndex(Math.max(0, Math.min(points.length - 1, Math.round(raw))));
  }

  return (
    <figure className="chart-frame" ref={frameRef}>
      <svg
        className="line-chart"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={ariaLabel}
        onPointerMove={event => updateHover(event.clientX, event.currentTarget)}
        onPointerLeave={() => setHoverIndex(null)}
      >
        {model.ticks.map((tick, index) => (
          <g key={index}>
            <line className="chart-grid" x1={margin.left} x2={width - margin.right} y1={tick.y} y2={tick.y} />
            <text className="chart-tick" x={margin.left - 8} y={tick.y + 4} textAnchor="end">
              {axisCents(tick.value)}
            </text>
          </g>
        ))}
        <line className="chart-baseline" x1={margin.left} x2={width - margin.right} y1={height - margin.bottom} y2={height - margin.bottom} />
        {seriesOrder.map(index => (
          <path
            key={seriesNames[index]}
            className={`chart-series chart-series-${index} ${dashedSeries.includes(index) ? 'chart-series-dashed' : ''}`}
            d={model.paths[index]}
          />
        ))}
        {points.length === 1 &&
          seriesOrder.map(seriesIndex => {
            const value = points[0].values[seriesIndex];
            return value === null ? null : (
              <circle
                key={seriesNames[seriesIndex]}
                className={`chart-single-point chart-series-${seriesIndex}`}
                cx={model.x(0)}
                cy={model.y(value)}
                r="3"
              />
            );
          })}
        {labelIndexes.map(index => (
          <text key={points[index].date} className="chart-date" x={model.x(index)} y={height - 8} textAnchor={index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'}>
            {shortDate(points[index].date)}
          </text>
        ))}
        {hoverPoint && hoverIndex !== null && (
          <g className="chart-hover">
            <line x1={model.x(hoverIndex)} x2={model.x(hoverIndex)} y1={margin.top} y2={height - margin.bottom} />
            {hoverPoint.values.map((value, seriesIndex) =>
              value === null ? null : (
                <circle key={seriesNames[seriesIndex]} cx={model.x(hoverIndex)} cy={model.y(value)} r="3" className={`chart-hover-point chart-series-${seriesIndex}`} />
              ),
            )}
            <text x={hoverTextX} y={margin.top + 5}>
              {shortDate(hoverPoint.date)}
            </text>
            {hoverPoint.values.map((value, seriesIndex) => (
              <text key={seriesNames[seriesIndex]} x={hoverTextX} y={margin.top + 21 + seriesIndex * 15}>
                {seriesNames[seriesIndex]} {valueFormatter(value)}
              </text>
            ))}
          </g>
        )}
      </svg>
      {points.length === 1 && <p className="chart-note">Only one day of data is available.</p>}
      {seriesNames.length > 1 && (
        <figcaption className="chart-legend">
          {seriesNames.map((name, index) => (
            <span key={name} className={dashedSeries.includes(index) ? 'legend-dashed' : ''}>
              {name}
            </span>
          ))}
        </figcaption>
      )}
      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            {seriesNames.map(name => (
              <th scope="col" key={name}>{name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {points.map(point => (
            <tr key={point.date}>
              <th scope="row">{point.date}</th>
              {point.values.map((value, index) => (
                <td key={seriesNames[index]}>{valueFormatter(value)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
