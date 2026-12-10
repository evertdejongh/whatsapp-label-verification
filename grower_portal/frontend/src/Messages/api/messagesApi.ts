import { httpClient } from '../../Shared/services/HttpClient';

export interface IMessage {
  group_id: string;
  sort_key: string;
  sender_id: string;
  sender_email: string;
  body: string;
  created_at: string;
}

export const messagesApi = {
  list: (groupId: string) =>
    httpClient.get<{ items: IMessage[] }>('/messages', { params: { group_id: groupId } }).then((r) => r.data.items),
  send: (groupId: string, body: string) =>
    httpClient.post<IMessage>('/messages', { group_id: groupId, body }).then((r) => r.data),
};
