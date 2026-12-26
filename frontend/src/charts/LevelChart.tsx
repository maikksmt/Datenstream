import { LineChart } from 'echarts/charts'
import { GridComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useMemo, useRef } from 'react'
import type { MeasurementPage, Reference } from '../api/types'
import { formatDateTime, formatNumber, formatTime } from '../lib/format'
import { axisBounds, hourTicks, toPoints, valueRange, visibleReferences } from './series'

echarts.use([LineChart, GridComponent, TooltipComponent, MarkLineComponent, CanvasRenderer])

const INK = '#e8eef3'
const MUTED = '#9fb0bf'
const GRID = '#223140'
const LINE = '#338ced'
const SURFACE = '#121b24'
// Canvas kennt kein „inherit“ und fiele sonst auf 10px zurück.
const FONT = "system-ui, 'Segoe UI', Roboto, 'Liberation Sans', Arial, sans-serif"

interface Props {
  page: MeasurementPage
  references: readonly Reference[]
  label: string
  fontSize: number
  pixelRatio: number
}

export function LevelChart({ page, references, label, fontSize, pixelRatio }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)

  useEffect(() => {
    if (!container.current) return
    const instance = echarts.init(container.current, null, { devicePixelRatio: pixelRatio })
    chart.current = instance
    const observer = new ResizeObserver(() => {
      instance.resize()
    })
    observer.observe(container.current)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [pixelRatio])

  const option = useMemo(() => {
    const points = toPoints(page)
    const range = valueRange(points)
    if (!range) return null
    const bounds = axisBounds(range, page.unit)
    const start = Date.parse(page.start)
    const end = Date.parse(page.end)
    const ticks = hourTicks(start, end)
    const text = { color: MUTED, fontSize, fontFamily: FONT }
    return {
      animation: false,
      grid: { left: 8, right: 24, top: fontSize * 1.6, bottom: 4, containLabel: true },
      xAxis: {
        type: 'value',
        min: start,
        max: end,
        axisLine: { lineStyle: { color: GRID } },
        axisTick: { customValues: ticks, lineStyle: { color: GRID } },
        axisLabel: {
          ...text,
          customValues: ticks,
          formatter: (value: number) => formatTime(value),
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: 'value',
        min: bounds[0],
        max: bounds[1],
        splitNumber: 4,
        name: page.unit,
        nameTextStyle: { ...text, align: 'right' },
        axisLabel: {
          ...text,
          hideOverlap: true,
          formatter: (value: number) => formatNumber(value, page.unit),
        },
        splitLine: { lineStyle: { color: GRID, width: 1 } },
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: SURFACE,
        borderColor: GRID,
        textStyle: { color: INK, fontSize, fontFamily: FONT },
        axisPointer: { lineStyle: { color: MUTED } },
        // renderMode richText: Text aus der Quelle wird nie als HTML interpretiert.
        renderMode: 'richText',
        formatter: (raw: unknown) => {
          const first = (raw as { value: [number, number | null] }[])[0]
          if (!first || first.value[1] === null) return ''
          const [at, value] = first.value
          return `${formatDateTime(at)} Uhr: ${formatNumber(value, page.unit)} ${page.unit}`
        },
      },
      series: [
        {
          type: 'line',
          data: points,
          connectNulls: false,
          showSymbol: false,
          symbolSize: 8,
          lineStyle: { color: LINE, width: Math.max(2, fontSize / 7) },
          itemStyle: { color: LINE, borderColor: SURFACE, borderWidth: 2 },
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: MUTED, width: 1.5, type: [6, 4] },
            label: { ...text, position: 'insideStartTop' },
            data: visibleReferences(references, bounds).map((item) => ({
              yAxis: item.value,
              label: { formatter: `${item.code} ${formatNumber(item.value, page.unit)}` },
            })),
          },
        },
      ],
    }
  }, [page, references, fontSize])

  useEffect(() => {
    // Dieselbe Instanz erhält nur neue Daten; notMerge entfernt alte Bezugslinien.
    if (option) chart.current?.setOption(option, { notMerge: true })
  }, [option, pixelRatio])

  return <div ref={container} className="chart" role="img" aria-label={label} />
}
