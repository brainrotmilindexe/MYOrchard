export type TabProps = {
  dataset: any;
  reload: () => void;
  table: string;
  setTable: (name: string) => void;
};

export function columnsOf(dataset: any, table: string): any[] {
  const found = dataset?.table_details?.find((t: any) => t.name === table);
  return found?.columns ?? [];
}

export function numericColumns(dataset: any, table: string): any[] {
  return columnsOf(dataset, table).filter((c: any) => c.dtype && /int|float|double|decimal/i.test(c.dtype));
}

export function dateColumns(dataset: any, table: string): any[] {
  return columnsOf(dataset, table).filter((c: any) => c.role === "date");
}

export function tableOptions(dataset: any): { value: string; label: string }[] {
  return (dataset?.table_details ?? []).map((t: any) => ({
    value: t.name,
    label: `${t.name} · ${t.n_rows.toLocaleString()} rows`,
  }));
}

export function columnOptions(columns: any[], filter?: (c: any) => boolean) {
  return columns.filter(filter ?? (() => true)).map((c: any) => ({ value: c.name, label: `${c.name} (${c.role})` }));
}
