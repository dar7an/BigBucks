import {useEffect, useId, useMemo, useRef, useState, type KeyboardEvent} from 'react';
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

function pointValuesText(point: LineChartPoint, seriesNames: string[], valueFormatter: (value: number | null) => string) {
  return seriesNames.map((name, index) => `${name} ${valueFormatter(point.values[index] ?? null)}`).join('; ');
}

export function LineChart({points, seriesNames, ariaLabel, dashedSeries = [], valueFormatter = cents}: LineChartProps) {
  const frameRef = useRef<HTMLElement | null>(null);
  const instructionsId = useId();
  const [frameWidth, setFrameWidth] = useState(720);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);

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
    if (points.length < 2 || !values.length) return null;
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
    const x = (index: number) => margin.left + (index / (points.length - 1)) * innerWidth;
    const y = (value: number) => margin.top + (1 - (value - min) / (max - min)) * innerHeight;
    const paths = seriesNames.map((_, seriesIndex) => {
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
    const availablePoint = points.find(point => point.values.some(value => value !== null));
    return (
      <div className="chart-empty" role="status">
        <p>{availablePoint ? 'Insufficient data to draw a meaningful chart.' : 'No chart data is available.'}</p>
        {availablePoint && (
          <p className="chart-empty-detail">
            Only {shortDate(availablePoint.date)} is available: {pointValuesText(availablePoint, seriesNames, valueFormatter)}.
          </p>
        )}
      </div>
    );
  }

  const seriesOrder = seriesNames
    .map((_, index) => index)
    .sort((a, b) => Number(!dashedSeries.includes(a)) - Number(!dashedSeries.includes(b)));
  const clampIndex = (index: number) => Math.max(0, Math.min(points.length - 1, index));
  const selectionIndex = clampIndex(selectedIndex ?? points.length - 1);
  const activeIndex = hoverIndex ?? (selectedIndex === null ? null : selectionIndex);
  const activePoint = activeIndex === null ? null : points[activeIndex];
  const selectionPoint = points[selectionIndex];
  const middleIndex = Math.floor((points.length - 1) / 2);
  const labelIndexes = [...new Set(compact ? [0, points.length - 1] : [0, middleIndex, points.length - 1])].filter(
    index => index >= 0,
  );

  function indexAt(clientX: number, currentTarget: SVGSVGElement) {
    const rect = currentTarget.getBoundingClientRect();
    const ratio = (clientX - rect.left) / rect.width;
    const xPixels = ratio * width;
    const raw = ((xPixels - margin.left) / innerWidth) * (points.length - 1);
    return clampIndex(Math.round(raw));
  }

  function selectIndex(index: number) {
    setHoverIndex(null);
    setSelectedIndex(clampIndex(index));
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const pageStep = Math.max(1, Math.round(points.length / 10));
    const moves: Record<string, number> = {
      ArrowLeft: selectionIndex - 1,
      ArrowDown: selectionIndex - 1,
      ArrowRight: selectionIndex + 1,
      ArrowUp: selectionIndex + 1,
      PageDown: selectionIndex - pageStep,
      PageUp: selectionIndex + pageStep,
      Home: 0,
      End: points.length - 1,
    };
    if (!(event.key in moves)) {
      if (event.key === 'Escape' && selectedIndex !== null) {
        event.preventDefault();
        setSelectedIndex(null);
      }
      return;
    }
    event.preventDefault();
    selectIndex(moves[event.key]);
  }

  return (
    <figure className="chart-frame" ref={frameRef}>
      <svg
        className="line-chart"
        viewBox={`0 0 ${width} ${height}`}
        role="slider"
        tabIndex={0}
        aria-label={ariaLabel}
        aria-describedby={instructionsId}
        aria-orientation="horizontal"
        aria-valuemin={1}
        aria-valuemax={points.length}
        aria-valuenow={selectionIndex + 1}
        aria-valuetext={`${shortDate(selectionPoint.date)}: ${pointValuesText(selectionPoint, seriesNames, valueFormatter)}`}
        onFocus={() => {
          if (selectedIndex === null) setSelectedIndex(points.length - 1);
        }}
        onKeyDown={onKeyDown}
        onPointerMove={event => setHoverIndex(indexAt(event.clientX, event.currentTarget))}
        onPointerDown={event => {
          const index = indexAt(event.clientX, event.currentTarget);
          setHoverIndex(index);
          if (event.pointerType !== 'mouse') setSelectedIndex(index);
        }}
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
        {labelIndexes.map(index => (
          <text key={points[index].date} className="chart-date" x={model.x(index)} y={height - 8} textAnchor={index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'}>
            {shortDate(points[index].date)}
          </text>
        ))}
        {activePoint && activeIndex !== null && (
          <g className="chart-hover">
            <line x1={model.x(activeIndex)} x2={model.x(activeIndex)} y1={margin.top} y2={height - margin.bottom} />
            {activePoint.values.map((value, seriesIndex) =>
              value === null ? null : (
                <circle key={seriesNames[seriesIndex]} cx={model.x(activeIndex)} cy={model.y(value)} r="3.5" className={`chart-hover-point chart-series-${seriesIndex}`} />
              ),
            )}
          </g>
        )}
      </svg>
      <p id={instructionsId} className="sr-only">
        Use the left and right arrow keys to inspect exact values by date. Home and End move to the ends. Escape clears the selected point.
      </p>
      <div className="chart-readout" aria-hidden="true">
        {activePoint ? (
          <>
            <span>{shortDate(activePoint.date)}</span>
            {activePoint.values.map((value, index) => (
              <span key={seriesNames[index]}>{seriesNames[index]} {valueFormatter(value)}</span>
            ))}
          </>
        ) : (
          <span className="chart-readout-hint">Hover, tap, or focus the chart for exact values.</span>
        )}
      </div>
      {seriesNames.length > 1 && (
        <figcaption className="chart-legend">
          {seriesNames.map((name, index) => (
            <span key={name} className={dashedSeries.includes(index) ? 'legend-dashed' : ''}>
              {name}
            </span>
          ))}
        </figcaption>
      )}
      <div className="sr-only">
        <table>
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
      </div>
    </figure>
  );
}
