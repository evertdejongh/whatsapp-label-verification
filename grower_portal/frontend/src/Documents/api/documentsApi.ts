import { httpClient } from '../../Shared/services/HttpClient';

export interface IDocument {
  doc_id: string;
  title: string;
  s3_key: string;
  content_type: string;
  target: string | string[];
  category: string;
  uploaded_by: string;
  uploaded_at: string;
  view_url: string | null;
  download_url: string | null;
  broadcast_result?: { sent: number; failed: number; recipients: number; error?: string };
}

export const UNCATEGORIZED = 'Uncategorized';

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      resolve(result.split(',')[1]);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

export const documentsApi = {
  list: () => httpClient.get<{ items: IDocument[] }>('/documents').then((r) => r.data.items),
  upload: async (file: File, title: string, category: string, target: string | string[], broadcast: boolean) => {
    const content_b64 = await fileToBase64(file);
    return httpClient
      .post<IDocument>('/documents', {
        title,
        category,
        filename: file.name,
        content_type: file.type || 'application/octet-stream',
        content_b64,
        target,
        broadcast,
      })
      .then((r) => r.data);
  },
  update: async (id: string, data: { title?: string; category?: string; target?: string | string[]; replacementFile?: File }) => {
    const payload: Record<string, unknown> = { title: data.title, category: data.category, target: data.target };
    if (data.replacementFile) {
      payload.content_b64 = await fileToBase64(data.replacementFile);
      payload.filename = data.replacementFile.name;
      payload.content_type = data.replacementFile.type || 'application/octet-stream';
    }
    return httpClient.put<IDocument>(`/documents/${id}`, payload).then((r) => r.data);
  },
  remove: (id: string) => httpClient.delete(`/documents/${id}`),
};
