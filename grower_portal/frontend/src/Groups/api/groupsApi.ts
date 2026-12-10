import { httpClient } from '../../Shared/services/HttpClient';

export interface IGroup {
  group_id: string;
  name: string;
  description: string;
  created_by: string;
  created_at: string;
}

export const groupsApi = {
  list: () => httpClient.get<{ items: IGroup[] }>('/groups').then((r) => r.data.items),
  create: (data: { name: string; description?: string }) =>
    httpClient.post<IGroup>('/groups', data).then((r) => r.data),
  update: (id: string, data: Partial<Pick<IGroup, 'name' | 'description'>>) =>
    httpClient.put<IGroup>(`/groups/${id}`, data).then((r) => r.data),
  remove: (id: string) => httpClient.delete(`/groups/${id}`),
};
