import allocationCsv from './allocation.csv?raw';

const [header, ...lines] = allocationCsv.trim().split(/\r?\n/);
const columns = header.split(',');
const cityIndex = columns.indexOf('city');
const tierIndex = columns.indexOf('tang');
const existingIndex = columns.indexOf('n_may_hien_co');
const addedIndex = columns.indexOf('n_nen_them');
const versionIndex = columns.indexOf('data_version');

function readCount(value: string | undefined): number | null {
  return value == null || value === '' ? null : Number(value);
}

export const allocationRows = lines.map((line) => {
  const values = line.split(',');
  return {
    city: values[cityIndex],
    tier: values[tierIndex],
    existing: readCount(values[existingIndex]),
    added: readCount(values[addedIndex]),
    version: values[versionIndex],
  };
});
