/**
 * BlanketRun API client — communicates with the local API Gateway / Lambda backend.
 * Zero mock fallbacks: every displayed figure and status originates from SQLite via HTTP.
 */

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message, status, code, details) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code || 'API_ERROR';
    this.details = details || null;
  }
}

async function request(method, path, { body, query, actor } = {}) {
  const qs = query
    ? new URLSearchParams(
        Object.entries(query).filter(([, v]) => v !== undefined && v !== null && String(v).trim() !== '')
      ).toString()
    : '';
  const url = `${BASE_URL}${path}${qs ? `?${qs}` : ''}`;

  const headers = { Accept: 'application/json' };
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  if (actor) {
    headers['X-Actor-Name'] = actor;
  }

  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    throw new ApiError(
      'Unable to reach BlanketRun API. Ensure the local backend server is running on port 3001 (or SAM local on port 3000).',
      0,
      'NETWORK_ERROR'
    );
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    throw new ApiError(
      payload?.error || `Request failed (${response.status}).`,
      response.status,
      payload?.error_code || 'HTTP_ERROR',
      payload?.details
    );
  }

  return payload;
}

export const api = {
  getHealth: () => request('GET', '/api/health'),
  getStats: () => request('GET', '/api/stats'),
  getItemTypes: () => request('GET', '/api/item-types'),
  getAudit: (query) => request('GET', '/api/audit', { query }),
  resetDemo: () => request('POST', '/api/admin/reset-demo', { actor: 'Coordinator' }),

  listDonations: (query) => request('GET', '/api/donations', { query }),
  createDonation: (payload) => request('POST', '/api/donations', { body: payload, actor: payload.donor_name }),

  listVolunteers: () => request('GET', '/api/volunteers'),
  createVolunteer: (payload) => request('POST', '/api/volunteers', { body: payload, actor: payload.name }),

  listTasks: (query) => request('GET', '/api/tasks', { query }),
  getTask: (id) => request('GET', `/api/tasks/${id}`),
  claimTask: (id, volunteerId, actor) =>
    request('POST', `/api/tasks/${id}/claim`, { body: { volunteer_id: volunteerId }, actor }),
  updateTaskStatus: (id, payload, actor) =>
    request('PATCH', `/api/tasks/${id}/status`, { body: payload, actor }),

  listShelters: (query) => request('GET', '/api/shelters', { query }),
  createShelter: (payload) => request('POST', '/api/shelters', { body: payload, actor: 'Coordinator' }),
  listRequests: (query) => request('GET', '/api/requests', { query }),
  createShelterRequest: (shelterId, payload) =>
    request('POST', `/api/shelters/${shelterId}/requests`, { body: payload, actor: 'Coordinator' }),
  updateRequest: (id, payload) =>
    request('PATCH', `/api/requests/${id}`, { body: payload, actor: 'Coordinator' }),

  getInventory: (query) => request('GET', '/api/inventory', { query }),
  getInventoryMovements: (query) => request('GET', '/api/inventory/movements', { query }),

  listDistributions: (query) => request('GET', '/api/distributions', { query }),
  listAllocationRuns: () => request('GET', '/api/allocations/runs'),
  previewAllocation: () => request('POST', '/api/allocations/preview'),
  runAllocation: (actor = 'Coordinator') => request('POST', '/api/allocations/run', { actor }),
  updateDistributionStatus: (id, payload, actor = 'Coordinator') =>
    request('PATCH', `/api/distributions/${id}/status`, { body: payload, actor }),
};
