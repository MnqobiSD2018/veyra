import type { ProductDetail } from '@/types';
import { Drawer } from '@/components/common/Drawer';

function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="-mx-5 overflow-x-auto px-5 sm:-mx-6 sm:px-6">
      <table className="w-full text-left text-sm tabular-nums">
        <thead><tr className="border-b border-ink">{head.map((h) => <th key={h} scope="col" className="py-2.5 pr-3 font-medium whitespace-nowrap">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r[0]} className="border-b border-line">{r.map((v, i) => i ? <td key={i} className="py-3 pr-3 text-soft">{v}</td> : <th key={i} scope="row" className="py-3 pr-3 font-medium">{v}</th>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

/** The garment's own measurements when the seller gave them, then the general chart for the category. */
export function SizeGuide({ product: p, open, onClose }: { product: ProductDetail; open: boolean; onClose: () => void }) {
  const m = p.measurements;
  const c = p.sizeChart;
  const unit = m?.unit === 'in' ? 'inches' : 'centimetres';
  return (
    <Drawer open={open} onClose={onClose} side="centre" label="Size guide" header={<h2 className="display text-2xl">Size guide</h2>}>
      <div className="space-y-9 px-5 py-6 sm:px-6">
        {m && (
          <section>
            <h3 className="mb-3 font-medium">This piece</h3>
            <Table head={['Size', ...m.columns]} rows={m.rows} />
            <p className="mt-3 text-sm text-soft">Garment measurements in {unit}, taken flat.</p>
          </section>
        )}
        {c && (
          <section>
            {m && <h3 className="mb-3 font-medium">{c.name}</h3>}
            <Table head={c.columns} rows={c.rows} />
            <p className="mt-3 text-sm text-soft">{c.note} Between two sizes? Take the larger one.</p>
          </section>
        )}
      </div>
    </Drawer>
  );
}
