import { httpClient } from '../../Shared/services/HttpClient';

export interface IEvent {
  event_id: string;
  title: string;
  description: string;
  start: string;
  end: string;
  location: string;
  target: string | string[];
  author: string;
  created_at: string;
  broadcast_result?: { sent: number; failed: number; recipients: number; error?: string };
}

export const eventsApi = {
  list: () => httpClient.get<{ items: IEvent[] }>('/events').then((r) => r.data.items),
  create: (data: {
    title: string;
    description: string;
    start: string;
    end: string;
    location: string;
    target: string | string[];
    broadcast?: boolean;
  }) => httpClient.post<IEvent>('/events', data).then((r) => r.data),
  update: (
    id: string,
    data: Partial<{
      title: string;
      description: string;
      start: string;
      end: string;
      location: string;
      target: string | string[];
      broadcast?: boolean;
    }>,
  ) => httpClient.put<IEvent>(`/events/${id}`, data).then((r) => r.data),
  remove: (id: string) => httpClient.delete(`/events/${id}`),
};
