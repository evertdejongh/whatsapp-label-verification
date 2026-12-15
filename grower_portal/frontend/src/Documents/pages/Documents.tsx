import { useMemo, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Button from 'react-bootstrap/Button';
import Badge from 'react-bootstrap/Badge';
import Modal from 'react-bootstrap/Modal';
import Form from 'react-bootstrap/Form';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { useAuth } from '../../Shared/context/AuthContext';
import { naturalCompare } from '../../Shared/utils/naturalCompare';
import { TargetPicker } from '../../Admin/components/TargetPicker';
import { CategoryPicker } from '../../Categories/components/CategoryPicker';
import { documentsApi, UNCATEGORIZED, type IDocument } from '../api/documentsApi';
import { groupsApi } from '../../Groups/api/groupsApi';

function formatTimestamp(iso: string) {
  const date = new Date(iso);
  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }
  const diffDays = Math.floor((now.getTime() - date.getTime()) / 86400000);
  if (diffDays < 7) {
    return date.toLocaleDateString([], { weekday: 'long' });
  }
  return date.toLocaleDateString();
}

export function Documents() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data: documents, isLoading } = useQuery({ queryKey: ['documents'], queryFn: documentsApi.list });
  const { data: groups } = useQuery({ queryKey: ['groups'], queryFn: groupsApi.list });

  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [sortField, setSortField] = useState<'title' | 'category' | 'date'>('date');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [editing, setEditing] = useState<IDocument | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editCategory, setEditCategory] = useState('');
  const [editTarget, setEditTarget] = useState<'all' | string[]>('all');
  const [replacementFile, setReplacementFile] = useState<File | null>(null);

  const categoryOf = (doc: IDocument) => doc.category?.trim() || UNCATEGORIZED;

  const toggleSort = (field: 'title' | 'category' | 'date') => {
    if (sortField === field) {
      setSortDir((dir) => (dir === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir(field === 'date' ? 'desc' : 'asc');
    }
  };

  const categories = useMemo(() => {
    const counts = new Map<string, number>();
    for (const doc of documents ?? []) {
      const cat = categoryOf(doc);
      counts.set(cat, (counts.get(cat) ?? 0) + 1);
    }
    return [...counts.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [documents]);

  const visibleDocs = useMemo(() => {
    let items = selectedCategory ? (documents ?? []).filter((doc) => categoryOf(doc) === selectedCategory) : documents ?? [];
    const query = search.trim().toLowerCase();
    if (query) {
      items = items.filter(
        (doc) => doc.title.toLowerCase().includes(query) || categoryOf(doc).toLowerCase().includes(query),
      );
    }
    const dir = sortDir === 'asc' ? 1 : -1;
    return [...items].sort((a, b) => {
      if (sortField === 'title') return naturalCompare(a.title, b.title) * dir;
      if (sortField === 'category') return naturalCompare(categoryOf(a), categoryOf(b)) * dir;
      return (new Date(a.uploaded_at).getTime() - new Date(b.uploaded_at).getTime()) * dir;
    });
  }, [documents, selectedCategory, search, sortField, sortDir]);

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
      documentsApi.update(editing!.doc_id, {
        title: editTitle,
        category: editCategory,
        target: editTarget,
        replacementFile: replacementFile ?? undefined,
      }),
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
    setEditCategory(doc.category ?? '');
    setEditTarget(doc.target === 'all' ? 'all' : (Array.isArray(doc.target) ? doc.target : [doc.target]));
    setReplacementFile(null);
  };

  const audienceChips = (target: string | string[]) => {
    if (target === 'all') return <Badge bg="secondary" className="rounded-pill fw-normal">All growers</Badge>;
    const ids = Array.isArray(target) ? target : [target];
    return ids.map((id) => (
      <Badge bg="secondary" className="rounded-pill fw-normal me-1" key={id}>
        {groups?.find((g) => g.group_id === id)?.name ?? id}
      </Badge>
    ));
  };

  if (isLoading) {
    return (
      <div>
        <PageHeading title="Documents" />
        <Spinner animation="border" size="sm" />
      </div>
    );
  }

  if (!documents || documents.length === 0) {
    return (
      <div>
        <PageHeading title="Documents" />
        <p className="text-muted">No documents shared yet.</p>
      </div>
    );
  }

  return (
    <div>
      <PageHeading title="Documents" />

      <Form.Control
        type="search"
        placeholder="Search documents..."
        className="mb-3"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />

      <div className="d-flex gap-2 mb-3 pb-1" style={{ overflowX: 'auto' }}>
        <Button
          size="sm"
          variant={selectedCategory === null ? 'dark' : 'outline-secondary'}
          className="rounded-pill flex-shrink-0"
          onClick={() => setSelectedCategory(null)}
        >
          All
        </Button>
        {categories.map(([name, count]) => (
          <Button
            key={name}
            size="sm"
            variant={selectedCategory === name ? 'dark' : 'outline-secondary'}
            className="rounded-pill flex-shrink-0"
            onClick={() => setSelectedCategory(name)}
          >
            {name} <span className="opacity-75">{count}</span>
          </Button>
        ))}
      </div>

      {visibleDocs.length === 0 && <p className="text-muted">No documents match your search.</p>}

      <div className="d-flex align-items-center gap-3 px-2 mb-2">
        <span className="text-white-50 small">Sort by</span>
        {([
          ['title', 'Title'],
          ['category', 'Category'],
          ['date', 'Date'],
        ] as const).map(([field, label]) => (
          <button
            key={field}
            type="button"
            className="btn btn-link btn-sm p-0 text-decoration-none fw-semibold"
            style={{ color: sortField === field ? '#fff' : 'var(--bs-secondary-color)' }}
            onClick={() => toggleSort(field)}
          >
            {label}
            {sortField === field && <span className="ms-1">{sortDir === 'asc' ? '▲' : '▼'}</span>}
          </button>
        ))}
      </div>

      <div className="rounded overflow-hidden" style={{ background: '#1c1f26' }}>
        {visibleDocs.map((doc, i) => (
          <div
            key={doc.doc_id}
            className="d-flex align-items-start px-3 py-3"
            style={{ borderTop: i === 0 ? 'none' : '1px solid #2b2f38' }}
          >
            <div
              className="d-flex align-items-center justify-content-center flex-shrink-0 rounded"
              style={{ width: 40, height: 40, background: '#2b2f38', fontSize: '1.2rem' }}
              aria-hidden
            >
              📄
            </div>
            <div className="flex-grow-1 ms-3" style={{ minWidth: 0 }}>
              <div className="d-flex justify-content-between align-items-start gap-2">
                <span className="fw-bold text-white text-truncate">{doc.title}</span>
                <span className="text-white-50 small flex-shrink-0">{formatTimestamp(doc.uploaded_at)}</span>
              </div>
              <div className="text-white-50 small mb-2">{categoryOf(doc)}</div>
              <div className="d-flex flex-wrap gap-1 align-items-center">
                {user?.isAdmin && audienceChips(doc.target)}
                <Button
                  size="sm"
                  variant="outline-light"
                  className="rounded-pill"
                  href={doc.view_url ?? undefined}
                  disabled={!doc.view_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  View
                </Button>
                <Button
                  size="sm"
                  variant="light"
                  className="rounded-pill"
                  href={doc.download_url ?? undefined}
                  disabled={!doc.download_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  Download
                </Button>
                {user?.isAdmin && (
                  <>
                    <Button size="sm" variant="outline-light" className="rounded-pill" onClick={() => openEdit(doc)}>
                      Edit
                    </Button>
                    <Button
                      size="sm"
                      variant="outline-danger"
                      className="rounded-pill"
                      onClick={() => removeMutation.mutate(doc.doc_id)}
                    >
                      Delete
                    </Button>
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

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
            <CategoryPicker value={editCategory} onChange={setEditCategory} />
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
