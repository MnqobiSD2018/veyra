import { api } from './api';

export interface Health { status: 'ok' | 'degraded'; database: 'ok' | 'unavailable'; version: string }

export const getHealth = () => api.get<Health>('health/', undefined, { timeoutMs: 5000 });

/** Development aid: say in the console whether the API is reachable. Customers never see this. */
export function reportApiStatus() {
  getHealth()
    .then((h) => console.info(`[VEYRA] API ${h.version}: ${h.status}, database ${h.database}`))
    .catch((e: Error) => console.warn(`[VEYRA] API not reachable (${e.message}). Start the backend: see README.`));
}
