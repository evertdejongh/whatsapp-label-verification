import type { ReactNode } from 'react';
import Container from 'react-bootstrap/Container';
import { Header } from './Header';

export function MainLayout({ children }: { children: ReactNode }) {
  return (
    <div>
      <Header />
      <Container className="py-4">{children}</Container>
    </div>
  );
}
