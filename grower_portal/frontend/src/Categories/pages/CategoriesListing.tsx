import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import Table from 'react-bootstrap/Table';
import Form from 'react-bootstrap/Form';
import Button from 'react-bootstrap/Button';
import { toast } from 'react-toastify';
import { PageHeading } from '../../Shared/components/PageHeading';
import { categoriesApi } from '../api/categoriesApi';

export function CategoriesListing() {
  const queryClient = useQueryClient();
  const { data: categories } = useQuery({ queryKey: ['categories'], queryFn: categoriesApi.list });
  const [name, setName] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState('');

  const createMutation = useMutation({
    mutationFn: () => categoriesApi.create({ name }),
    onSuccess: () => {
      setName('');
      queryClient.invalidateQueries({ queryKey: ['categories'] });
      toast.success('Category created');
    },
    onError: () => toast.error('Could not create category'),
  });

  const updateMutation = useMutation({
    mutationFn: () => categoriesApi.update(editingId as string, { name: editingName }),
    onSuccess: () => {
      setEditingId(null);
      queryClient.invalidateQueries({ queryKey: ['categories'] });
      toast.success('Category renamed');
    },
    onError: () => toast.error('Could not rename category'),
  });

  const removeMutation = useMutation({
    mutationFn: (id: string) => categoriesApi.remove(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['categories'] });
      toast.success('Category deleted');
    },
  });

  return (
    <div>
      <PageHeading title="Manage Categories" />

      <Form
        className="d-flex gap-2 mb-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) createMutation.mutate();
        }}
      >
        <Form.Control placeholder="New category name" value={name} onChange={(e) => setName(e.target.value)} />
        <Button type="submit" disabled={!name.trim() || createMutation.isPending}>Add category</Button>
      </Form>

      <Table responsive hover>
        <thead>
          <tr>
            <th>Name</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {categories?.map((c) => (
            <tr key={c.category_id}>
              <td>
                {editingId === c.category_id ? (
                  <Form.Control
                    size="sm"
                    value={editingName}
                    onChange={(e) => setEditingName(e.target.value)}
                    autoFocus
                  />
                ) : (
                  c.name
                )}
              </td>
              <td className="d-flex gap-2">
                {editingId === c.category_id ? (
                  <>
                    <Button size="sm" onClick={() => updateMutation.mutate()} disabled={!editingName.trim()}>
                      Save
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setEditingId(null)}>
                      Cancel
                    </Button>
                  </>
                ) : (
                  <>
                    <Button
                      size="sm"
                      variant="outline-secondary"
                      onClick={() => {
                        setEditingId(c.category_id);
                        setEditingName(c.name);
                      }}
                    >
                      Rename
                    </Button>
                    <Button size="sm" variant="outline-danger" onClick={() => removeMutation.mutate(c.category_id)}>
                      Delete
                    </Button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
