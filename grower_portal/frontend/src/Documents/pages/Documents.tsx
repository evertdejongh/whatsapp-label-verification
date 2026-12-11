import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Table from 'react-bootstrap/Table';
import Button from 'react-bootstrap/Button';
import Badge from 'react-bootstrap/Badge';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { useAuth } from '../../Shared/context/AuthContext';
import { documentsApi } from '../api/documentsApi';
import { groupsApi } from '../../Groups/api/groupsApi';

export function Documents() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data: documents, isLoading } = useQuery({ queryKey: ['documents'], queryFn: documentsApi.list });
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });

  const removeMutation = useMutation({
    mutationFn: (id: string) => documentsApi.remove(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast.success('Document deleted');
    },
    onError: () => toast.error('Could not delete document'),
  });

  const audienceLabel = (target: string | string[]) => {
    if (target === 'all') return <Badge bg="secondary">All growers</Badge>;
    const ids = Array.isArray(target) ? target : [target];
    return ids.map((id) => (
      <Badge bg="secondary" className="me-1" key={id}>
        {groups?.find((g) => g.group_id === id)?.name ?? id}
      </Badge>
    ));
  };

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
              <th>Audience</th>
              <th>Uploaded</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {documents.map((doc) => (
              <tr key={doc.doc_id}>
                <td>{doc.title}</td>
                <td>{audienceLabel(doc.target)}</td>
                <td>{new Date(doc.uploaded_at).toLocaleString()}</td>
                <td className="d-flex gap-2">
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
                  {user?.isAdmin && (
                    <Button size="sm" variant="outline-danger" onClick={() => removeMutation.mutate(doc.doc_id)}>
                      Delete
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
