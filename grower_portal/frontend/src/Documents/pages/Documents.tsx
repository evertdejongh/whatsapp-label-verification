import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Table from 'react-bootstrap/Table';
import Button from 'react-bootstrap/Button';
import Badge from 'react-bootstrap/Badge';
import Modal from 'react-bootstrap/Modal';
import Form from 'react-bootstrap/Form';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { useAuth } from '../../Shared/context/AuthContext';
import { TargetPicker } from '../../Admin/components/TargetPicker';
import { documentsApi, type IDocument } from '../api/documentsApi';
import { groupsApi } from '../../Groups/api/groupsApi';

export function Documents() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data: documents, isLoading } = useQuery({ queryKey: ['documents'], queryFn: documentsApi.list });
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });

  const [editing, setEditing] = useState<IDocument | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editTarget, setEditTarget] = useState<'all' | string[]>('all');
  const [replacementFile, setReplacementFile] = useState<File | null>(null);

  const removeMutation = useMutation({
    mutationFn: (id: string) => documentsApi.remove(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast.success('Document deleted');
    },
    onError: () => toast.error('Could not delete document'),
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      documentsApi.update(editing!.doc_id, { title: editTitle, target: editTarget, replacementFile: replacementFile ?? undefined }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      toast.success('Document updated');
      setEditing(null);
    },
    onError: () => toast.error('Could not update document'),
  });

  const openEdit = (doc: IDocument) => {
    setEditing(doc);
    setEditTitle(doc.title);
    setEditTarget(doc.target === 'all' ? 'all' : (Array.isArray(doc.target) ? doc.target : [doc.target]));
    setReplacementFile(null);
  };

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
                    variant="outline-secondary"
                    href={doc.view_url ?? undefined}
                    disabled={!doc.view_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    View
                  </Button>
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
                    <>
                      <Button size="sm" variant="outline-secondary" onClick={() => openEdit(doc)}>
                        Edit
                      </Button>
                      <Button size="sm" variant="outline-danger" onClick={() => removeMutation.mutate(doc.doc_id)}>
                        Delete
                      </Button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}

      <Modal show={!!editing} onHide={() => setEditing(null)}>
        <Modal.Header closeButton><Modal.Title>Edit document</Modal.Title></Modal.Header>
        <Form
          onSubmit={(e) => {
            e.preventDefault();
            updateMutation.mutate();
          }}
        >
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label>Title</Form.Label>
              <Form.Control value={editTitle} onChange={(e) => setEditTitle(e.target.value)} required />
            </Form.Group>
            <TargetPicker value={editTarget} onChange={setEditTarget} />
            <Form.Group className="mb-3">
              <Form.Label>Replace file (optional)</Form.Label>
              <Form.Control
                type="file"
                onChange={(e) => setReplacementFile((e.target as HTMLInputElement).files?.[0] ?? null)}
              />
              <Form.Text muted>Leave empty to keep the current file.</Form.Text>
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
            <Button type="submit" disabled={updateMutation.isPending}>Save</Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </div>
  );
}
