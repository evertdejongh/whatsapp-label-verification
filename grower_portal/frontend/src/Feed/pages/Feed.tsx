import { useQuery } from '@tanstack/react-query';
import Spinner from 'react-bootstrap/Spinner';
import Card from 'react-bootstrap/Card';
import { PageHeading } from '../../Shared/components/PageHeading';
import { postsApi } from '../api/postsApi';

export function Feed() {
  const { data: posts, isLoading } = useQuery({ queryKey: ['posts'], queryFn: postsApi.list });

  return (
    <div>
      <PageHeading title="Feed" />
      {isLoading && <Spinner animation="border" size="sm" />}
      {!isLoading && posts?.length === 0 && <p className="text-muted">No announcements yet.</p>}
      {posts?.map((post) => (
        <Card key={post.post_id} className="mb-3">
          <Card.Body>
            <Card.Title>{post.title}</Card.Title>
            <Card.Subtitle className="mb-2 text-muted" style={{ fontSize: '0.85rem' }}>
              {post.author} &middot; {new Date(post.created_at).toLocaleString()}
            </Card.Subtitle>
            <Card.Text style={{ whiteSpace: 'pre-wrap' }}>{post.body}</Card.Text>
          </Card.Body>
        </Card>
      ))}
    </div>
  );
}
