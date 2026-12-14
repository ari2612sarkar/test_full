/** Identity colours for route alternatives, chosen to stay distinct from risk colours. */
const ROUTE_COLORS = ['#2563eb', '#7c3aed', '#0e7490', '#be185d', '#4d7c0f']

export function routeColor(providerRank: number): string {
  return ROUTE_COLORS[providerRank % ROUTE_COLORS.length]
}
