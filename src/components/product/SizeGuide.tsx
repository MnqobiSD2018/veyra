import type { Product } from '@/types';
import { Drawer } from '@/components/common/Drawer';

interface Chart { head: string[]; rows: string[][]; note: string }

const charts: Record<'women' | 'men' | 'denim' | 'shoes' | 'belt' | 'ring', Chart> = {
  women: { head: ['Size', 'UK', 'Bust', 'Waist', 'Hip'], rows: [['XS', '6', '80–83', '62–65', '88–91'], ['S', '8–10', '84–91', '66–73', '92–99'], ['M', '12', '92–95', '74–77', '100–103'], ['L', '14', '96–101', '78–83', '104–109'], ['XL', '16', '102–107', '84–90', '110–115']], note: 'Body measurements in centimetres.' },
  men: { head: ['Size', 'Chest', 'Waist', 'Sleeve'], rows: [['S', '89–94', '74–79', '63'], ['M', '95–100', '80–85', '64'], ['L', '101–106', '86–91', '65'], ['XL', '107–112', '92–97', '66'], ['XXL', '113–118', '98–104', '67']], note: 'Body measurements in centimetres.' },
  denim: { head: ['Size', 'UK', 'Waist', 'Hip'], rows: [['24', '6', '61–63', '86–88'], ['26', '8', '66–68', '91–93'], ['28', '10', '71–73', '96–98'], ['30', '12', '76–78', '101–103'], ['32', '14', '81–83', '106–108']], note: 'Body measurements in centimetres.' },
  shoes: { head: ['EU', 'UK', 'Foot length'], rows: [['36', '3', '22.9'], ['37', '4', '23.5'], ['38', '5', '24.1'], ['39', '6', '24.8'], ['40', '6.5', '25.4'], ['41', '7.5', '26.0'], ['42', '8', '26.7'], ['43', '9', '27.3'], ['44', '10', '27.9'], ['45', '10.5', '28.6']], note: 'Foot length in centimetres, heel to longest toe.' },
  belt: { head: ['Belt', 'Trouser waist'], rows: [['80 cm', '28–30 in'], ['90 cm', '31–33 in'], ['100 cm', '34–37 in'], ['110 cm', '38–41 in']], note: 'Measured from the buckle to the middle hole.' },
  ring: { head: ['Size', 'UK', 'Inside diameter'], rows: [['50', 'K', '15.9 mm'], ['52', 'L½', '16.6 mm'], ['54', 'N', '17.2 mm'], ['56', 'P', '17.8 mm']], note: 'Measure a ring you already own, inside edge to inside edge.' },
};

const chartFor = (p: Product): Chart =>
  p.group === 'shoes' ? charts.shoes : p.type === 'Denim' ? charts.denim : p.category === 'Belts' ? charts.belt : p.group === 'jewellery' ? charts.ring : p.department === 'men' ? charts.men : charts.women;

export function SizeGuide({ product, open, onClose }: { product: Product; open: boolean; onClose: () => void }) {
  const c = chartFor(product);
  return (
    <Drawer open={open} onClose={onClose} side="centre" label="Size guide" header={<h2 className="display text-2xl">Size guide</h2>}>
      <div className="px-5 py-6 sm:px-6">
        <table className="w-full text-left text-sm tabular-nums">
          <thead><tr className="border-b border-ink">{c.head.map((h) => <th key={h} scope="col" className="py-2.5 pr-2 font-medium">{h}</th>)}</tr></thead>
          <tbody>{c.rows.map((r) => <tr key={r[0]} className="border-b border-line">{r.map((v, i) => <td key={i} className={i ? 'py-3 pr-2 text-soft' : 'py-3 pr-2 font-medium'}>{v}</td>)}</tr>)}</tbody>
        </table>
        <p className="mt-4 text-sm text-soft">{c.note} Between two sizes? Take the larger one.</p>
      </div>
    </Drawer>
  );
}
