import { httpClient } from '../../Shared/services/HttpClient';

export interface IPost {
  post_id: string;
  title: string;
  body: string;
  target: string | string[];
  author: string;
  created_at: string;
  broadcast_result?: { sent: number; failed: number; recipients: number; error?: string };
}

export const postsApi = {
  list: () => httpClient.get<{ items: IPost[] }>('/posts').then((r) => r.data.items),
  create: (data: { title: string; body: string; target: string | string[]; broadcast?: boolean }) =>
    httpClient.post<IPost>('/posts', data).then((r) => r.data),
  remove: (id: string) => httpClient.delete(`/posts/${id}`),
};
