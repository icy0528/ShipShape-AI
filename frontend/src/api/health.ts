import { fetchResult } from './client'
import type { LiveHealth, ReadyHealth, RequestResult } from '../types/health'

export function fetchLiveHealth(): Promise<RequestResult<LiveHealth>> {
  return fetchResult<LiveHealth>('/health/live')
}

export function fetchReadyHealth(): Promise<RequestResult<ReadyHealth>> {
  return fetchResult<ReadyHealth>('/health/ready')
}
