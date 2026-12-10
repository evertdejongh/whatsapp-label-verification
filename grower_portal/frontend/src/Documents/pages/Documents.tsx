import { useQuery } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Table from 'react-bootstrap/Table';
import Button from 'react-bootstrap/Button';
import { PageHeading } from '../../Shared/components/PageHeading';
import { documentsApi } from '../api/documentsApi';

export function Documents() {
  const { data: documents, isLoading } = useQuery({ queryKey: ['documents'], queryFn: documentsApi.list });

  return (
    <div>
      <PageHeading title="Documents" />
      {isLoading && <Spinner animation="border" size="sm" />}
      {!isLoading && documents?.length === 0 && <p className="text-muted">No documents shared yet.</p>}
      {documents && documents.length > 0 && (
        <Table responsive hover>
          <thead>
            <tr>
              <th>Title</th>
              <th>Uploaded</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {documents.map((doc) => (
              <tr key={doc.doc_id}>
                <td>{doc.title}</td>
                <td>{new Date(doc.uploaded_at).toLocaleString()}</td>
                <td>
                  <Button
                    size="sm"
                    variant="outline-primary"
                    href={doc.download_url ?? undefined}
                    disabled={!doc.download_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Download
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
