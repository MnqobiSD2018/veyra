import type { CatalogueFilters } from '@/hooks/useCatalogueFilters';
import { Button } from '@/components/common/Button';
import { Drawer } from '@/components/common/Drawer';
import { plural } from '@/utils/format';
import { FilterPanel } from './FilterPanel';

/** Mobile and tablet filters: a sheet that rises from the bottom. */
export function FilterDrawer({ f, open, onClose }: { f: CatalogueFilters; open: boolean; onClose: () => void }) {
  return (
    <Drawer open={open} onClose={onClose} side="bottom" label="Filters" header={<h2 className="display text-2xl">Filters</h2>}
      footer={
        <div className="grid grid-cols-2 gap-3 px-5 py-4">
          <Button variant="outline" onClick={f.clear} disabled={!f.active}>Clear all</Button>
          <Button onClick={onClose}>{f.loading ? 'Updating' : `Show ${plural(f.count, 'item')}`}</Button>
        </div>
      }>
      <div className="px-5 pb-4"><FilterPanel f={f} /></div>
    </Drawer>
  );
}
