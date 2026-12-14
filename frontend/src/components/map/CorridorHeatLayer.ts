import L from 'leaflet'

import type { HeatCell } from '../../utils/heatmapCells'

const EARTH_CIRCUMFERENCE_M = 40_075_016.686
const MIN_RADIUS_PX = 10
const MAX_RADIUS_PX = 140

/**
 * Canvas layer that paints the corridor heatmap as soft radial blobs, one per
 * forecast point. Unlike a density heatmap it never sums overlapping points, so
 * a colour always means one measured category/value. `null` cells (no forecast)
 * are drawn as hatched grey so missing data is visible rather than blank.
 *
 * Redraws are coalesced into one per animation frame, so dragging the forecast
 * slider stays smooth no matter how quickly frames are pushed.
 */
export class CorridorHeatLayer extends L.Layer {
  private map: L.Map | null = null
  private canvas: HTMLCanvasElement | null = null
  private points: Array<[number, number]> = []
  private cells: Array<HeatCell | null> | null = null
  private radiusMeters = 30_000
  private frameRequest: number | null = null
  private hatch: CanvasPattern | null = null

  onAdd(map: L.Map): this {
    this.map = map
    const pane = map.getPane('heatmap') ?? map.createPane('heatmap')
    pane.style.zIndex = '350' // above tiles (200), below vectors (400)
    pane.style.pointerEvents = 'none'
    this.canvas = L.DomUtil.create('canvas', 'heatmap-layer', pane)
    map.on('moveend zoomend resize viewreset', this.scheduleDraw, this)
    map.on('zoomstart', this.hideDuringZoom, this)
    this.scheduleDraw()
    return this
  }

  onRemove(map: L.Map): this {
    map.off('moveend zoomend resize viewreset', this.scheduleDraw, this)
    map.off('zoomstart', this.hideDuringZoom, this)
    if (this.frameRequest !== null) cancelAnimationFrame(this.frameRequest)
    this.frameRequest = null
    this.canvas?.remove()
    this.canvas = null
    this.map = null
    return this
  }

  setPoints(points: Array<[number, number]>, radiusMeters: number): void {
    this.points = points
    this.radiusMeters = radiusMeters
    this.scheduleDraw()
  }

  /** `null` hides the heatmap entirely. */
  setCells(cells: Array<HeatCell | null> | null): void {
    this.cells = cells
    this.scheduleDraw()
  }

  private hideDuringZoom(): void {
    this.canvas?.classList.add('is-zooming')
  }

  private scheduleDraw(): void {
    if (this.frameRequest !== null || !this.map) return
    this.frameRequest = requestAnimationFrame(() => {
      this.frameRequest = null
      this.draw()
    })
  }

  private radiusPixels(map: L.Map): number {
    const latitude = (map.getCenter().lat * Math.PI) / 180
    const metersPerPixel = (EARTH_CIRCUMFERENCE_M * Math.abs(Math.cos(latitude))) / 2 ** (map.getZoom() + 8)
    return Math.min(Math.max(this.radiusMeters / metersPerPixel, MIN_RADIUS_PX), MAX_RADIUS_PX)
  }

  private hatchPattern(ctx: CanvasRenderingContext2D): CanvasPattern | null {
    if (this.hatch) return this.hatch
    const tile = document.createElement('canvas')
    tile.width = tile.height = 8
    const tctx = tile.getContext('2d')
    if (!tctx) return null
    tctx.strokeStyle = 'rgba(71, 85, 105, 0.45)'
    tctx.lineWidth = 1.5
    tctx.beginPath()
    tctx.moveTo(0, 8)
    tctx.lineTo(8, 0)
    tctx.stroke()
    this.hatch = ctx.createPattern(tile, 'repeat')
    return this.hatch
  }

  private draw(): void {
    const { map, canvas } = this
    if (!map || !canvas) return
    const size = map.getSize()
    const dpr = window.devicePixelRatio || 1
    if (canvas.width !== Math.round(size.x * dpr) || canvas.height !== Math.round(size.y * dpr)) {
      canvas.width = Math.round(size.x * dpr)
      canvas.height = Math.round(size.y * dpr)
      canvas.style.width = `${size.x}px`
      canvas.style.height = `${size.y}px`
    }
    L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]))
    canvas.classList.remove('is-zooming')

    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, size.x, size.y)
    const cells = this.cells
    if (!cells || cells.length !== this.points.length) return

    const radius = this.radiusPixels(map)
    const order = cells
      .map((cell, index) => ({ index, rank: cell ? cell.order : -1 }))
      .sort((a, b) => a.rank - b.rank)

    for (const { index } of order) {
      const [lat, lon] = this.points[index]
      const p = map.latLngToContainerPoint([lat, lon])
      if (p.x < -radius || p.y < -radius || p.x > size.x + radius || p.y > size.y + radius) continue
      const cell = cells[index]

      if (cell === null) {
        const pattern = this.hatchPattern(ctx)
        ctx.globalAlpha = 0.55
        ctx.fillStyle = pattern ?? 'rgba(148, 163, 184, 0.3)'
        ctx.beginPath()
        ctx.arc(p.x, p.y, radius * 0.55, 0, Math.PI * 2)
        ctx.fill()
        ctx.globalAlpha = 1
        continue
      }
      if (cell.alpha <= 0) continue

      const [r, g, b] = cell.rgb
      const gradient = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, radius)
      gradient.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${0.62 * cell.alpha})`)
      gradient.addColorStop(0.55, `rgba(${r}, ${g}, ${b}, ${0.38 * cell.alpha})`)
      gradient.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`)
      ctx.fillStyle = gradient
      ctx.fillRect(p.x - radius, p.y - radius, radius * 2, radius * 2)
    }
  }
}
