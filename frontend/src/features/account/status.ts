export type SystemStatus = {
  name: 'Findie API';
  stage: 'fastapi' | 'scaffold';
  database: 'ready' | 'unavailable';
  ai: 'ready' | 'unavailable';
  features: { business: boolean; authentication: boolean; storage: boolean };
};

export function readSystemStatus(value: unknown): SystemStatus {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('Phản hồi trạng thái không hợp lệ.');
  }

  const status = value as Partial<SystemStatus>;
  if (
    status.name !== 'Findie API' ||
    !['fastapi', 'scaffold'].includes(status.stage ?? '') ||
    !['ready', 'unavailable'].includes(status.database ?? '') ||
    !['ready', 'unavailable'].includes(status.ai ?? '') ||
    typeof status.features?.business !== 'boolean' ||
    typeof status.features?.authentication !== 'boolean' ||
    typeof status.features?.storage !== 'boolean'
  ) {
    throw new Error('Phản hồi trạng thái không đúng hợp đồng API.');
  }

  return status as SystemStatus;
}
