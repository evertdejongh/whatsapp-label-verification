import { httpClient } from '../../Shared/services/HttpClient';

export interface ICategory {
  category_id: string;
  name: string;
  created_by: string;
  created_at: string;
}

export const categoriesApi = {
  list: () => httpClient.get<{ items: ICategory[] }>('/categories').then((r) => r.data.items),
  create: (data: { name: string }) => httpClient.post<ICategory>('/categories', data).then((r) => r.data),
  update: (id: string, data: { name: string }) => httpClient.put<ICategory>(`/categories/${id}`, data).then((r) => r.data),
  remove: (id: string) => httpClient.delete(`/categories/${id}`),
};
