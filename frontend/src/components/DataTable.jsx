// One accessible table, reused by every section.
export default function DataTable({ caption, columns, rows, rowKey }) {
  if (!rows.length) return <p>Nothing to show.</p>;
  return (
    // Focusable container (non-landmark role="group") lets keyboard users scroll wide/tall tables.
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <div className="scroll" tabIndex={0} role="group" aria-label={`${caption} table`}>
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.header} scope="col">{c.header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={rowKey ? rowKey(row, index) : index}>
              {columns.map((c, colIndex) =>
                colIndex === 0 ? (
                  <th key={c.header} scope="row">{c.cell(row)}</th>
                ) : (
                  <td key={c.header}>{c.cell(row)}</td>
                )
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}