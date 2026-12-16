import { apiJson, apiPath } from '@/lib/api/client';
import type {
  DeliveryPackageListItem,
  DeliveryPackageRequest,
  DeliveryPackageResponse,
} from '@shared/api/delivery-package';

export async function createDeliveryPackage(
  request: DeliveryPackageRequest,
  signal?: AbortSignal,
): Promise<DeliveryPackageResponse> {
  return apiJson<DeliveryPackageResponse>('/delivery-packages', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  });
}

export async function listDeliveryPackages(
  signal?: AbortSignal,
): Promise<DeliveryPackageListItem[]> {
  return apiJson<DeliveryPackageListItem[]>('/delivery-packages', { signal });
}

export function deliveryPackageDownloadUrl(downloadPath: string): string {
  return apiPath(downloadPath);
}
