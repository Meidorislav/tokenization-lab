import { LanguageContext } from '../i18n'
import { useContext, useEffect, useRef } from 'react'
import { init, use as register, type ECharts } from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
register([CanvasRenderer, BarChart, GridComponent, TooltipComponent])
const axis = { fontFamily: 'JetBrains Mono Variable, monospace', fontSize: 12, color: '#646670' }
export default function Chart({
  rows,
  name,
  pick,
  active,
  compact = false,
}: {
  rows: [string, number | null][]
  name: string
  pick?: (index: number) => void
  active?: number
  compact?: boolean
}) {
  const lang = useContext(LanguageContext)
  const ref = useRef<HTMLDivElement>(null)
  const instance = useRef<ECharts | null>(null)
  useEffect(() => {
    const el = ref.current!
    const chart = init(el)
    instance.current = chart
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(el)
    return () => {
      observer.disconnect()
      chart.dispose()
      instance.current = null
    }
  }, [])
  useEffect(() => {
    const chart = instance.current!
    const accent = getComputedStyle(ref.current!).getPropertyValue('--accent').trim()
    const labels = new Intl.NumberFormat(lang, { notation: 'compact' })
    chart.setOption({
      animation: false,
      grid: { top: 16, bottom: 32, left: 60, right: 20 },
      tooltip: {
        trigger: 'item',
        borderRadius: 0,
        shadowBlur: 0,
        renderMode: 'richText',
        confine: true,
        valueFormatter: (v: number) => String(v),
      },
      xAxis: {
        type: 'category',
        data: rows.map((r) => r[0]),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: '#dcdfe9' } },
        axisLabel: { ...axis, overflow: 'truncate', width: 80 },
      },
      yAxis: {
        type: 'value',
        minInterval: rows.every(([, value]) => Number.isInteger(value)) ? 1 : 0,
        splitLine: { lineStyle: { color: '#edf0f5' } },
        axisLabel: {
          ...axis,
          formatter: (v: number) => labels.format(v),
        },
      },
      series: [
        {
          type: 'bar',
          name,
          barMaxWidth: 48,
          itemStyle: { color: '#a7afbf' },
          emphasis: { itemStyle: { color: accent } },
          data: rows.map((r, i) => ({
            value: r[1],
            itemStyle: { color: i === active ? accent : '#a7afbf' },
          })),
        },
      ],
    })
  }, [rows, name, active, lang])
  useEffect(() => {
    const chart = instance.current!
    if (pick) chart.on('click', (p) => pick(p.dataIndex))
    return () => {
      chart.off('click')
    }
  }, [pick])
  return <div ref={ref} className={compact ? 'chart compact' : 'chart'} role="img" aria-label={name} />
}
