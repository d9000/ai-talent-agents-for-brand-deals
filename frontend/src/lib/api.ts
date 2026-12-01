export type HealthResponse = {
  status: string
  version: string
}

export type ReadyResponse = {
  status: string
  database: string
}

export type SystemInfoResponse = {
  name: string
  version: string
  environment: string
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, {
    headers: { Accept: 'application/json' },
  })

  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`)
  }

  return (await response.json()) as T
}

export const api = {
  health: () => getJson<HealthResponse>('/healthz'),
  ready: () => getJson<ReadyResponse>('/readyz'),
  systemInfo: () => getJson<SystemInfoResponse>('/api/v1/system/info'),
}
