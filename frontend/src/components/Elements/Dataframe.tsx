import {
  ColumnDef,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable
} from '@tanstack/react-table';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { useMemo, useRef, useEffect, useState } from 'react';

import { IDataframeElement } from '@chainlit/react-client';

import Alert from '@/components/Alert';
import { Loader } from '@/components/Loader';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow
} from '@/components/ui/table';

import { useFetch } from 'hooks/useFetch';

interface DataframeData {
  index: (string | number)[];
  columns: string[];
  data: (string | number)[][];
  total?: number;
  page?: number;
  page_size?: number;
}

const _DataframeElement = ({ data }: { data: DataframeData }) => {
  const { index, columns, data: rowData, total } = data;
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const [displayedRows, setDisplayedRows] = useState(100); // Start with 100 rows
  const isLoadingMore = useRef(false);

  const tableColumns: ColumnDef<Record<string, string | number>>[] = useMemo(
    () =>
      columns.map((col: string) => ({
        accessorKey: col,
        header: ({ column }) => {
          const sort = column.getIsSorted();
          return (
            <div
              className="flex items-center cursor-pointer hover:bg-muted/50 px-2 py-1 rounded transition-colors"
              onClick={() => column.toggleSorting()}
            >
              {col}
              {sort === 'asc' && <ArrowUp className="ml-2 !size-3" />}
              {sort === 'desc' && <ArrowDown className="ml-2 !size-3" />}
            </div>
          );
        }
      })),
    [columns]
  );

  const allTableRows = useMemo(
    () =>
      rowData.map((row, idx) => {
        const rowObj: Record<string, string | number> = { id: index[idx] };
        columns.forEach((col, colIdx) => {
          rowObj[col] = row[colIdx];
        });
        return rowObj;
      }),
    [rowData, columns, index]
  );

  // Use all rows for sorting, but only display a subset for performance
  const visibleRows = useMemo(
    () => allTableRows.slice(0, displayedRows),
    [allTableRows, displayedRows]
  );

  const table = useReactTable({
    data: allTableRows, // Use all rows for sorting
    columns: tableColumns,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel()
  });

  // Get sorted rows and limit to displayed count
  const sortedRows = table.getSortedRowModel().rows;
  const rowsToDisplay = sortedRows.slice(0, displayedRows);
  const totalRows = total || allTableRows.length;
  const hasMoreRows = displayedRows < totalRows;

  // Infinite scroll handler
  useEffect(() => {
    const scrollContainer = scrollContainerRef.current;
    if (!scrollContainer || !hasMoreRows) return;

    const handleScroll = () => {
      if (isLoadingMore.current) return;

      const { scrollTop, scrollHeight, clientHeight } = scrollContainer;
      // Load more when user scrolls to 80% of the content
      if (scrollTop + clientHeight >= scrollHeight * 0.8) {
        isLoadingMore.current = true;
        // Load 100 more rows at a time
        setDisplayedRows((prev) => Math.min(prev + 100, totalRows));
        // Reset loading flag after a brief delay
        setTimeout(() => {
          isLoadingMore.current = false;
        }, 100);
      }
    };

    scrollContainer.addEventListener('scroll', handleScroll);
    return () => scrollContainer.removeEventListener('scroll', handleScroll);
  }, [hasMoreRows, totalRows]);

  return (
    <div className="flex flex-col h-full dataframe">
      <div className="rounded-md border overflow-hidden flex flex-col h-full">
        <div
          ref={scrollContainerRef}
          className="overflow-y-auto flex-1"
          style={{ maxHeight: '600px' }}
        >
          <Table>
            <TableHeader className="sticky top-0 bg-background z-10 border-b">
              {table.getHeaderGroups().map((headerGroup) => (
                <TableRow key={headerGroup.id}>
                  {headerGroup.headers.map((header) => (
                    <TableHead key={header.id} className="bg-muted/50">
                      {header.isPlaceholder
                        ? null
                        : flexRender(
                            header.column.columnDef.header,
                            header.getContext()
                          )}
                    </TableHead>
                  ))}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {rowsToDisplay.length ? (
                rowsToDisplay.map((row) => (
                  <TableRow key={row.id}>
                    {row.getVisibleCells().map((cell) => (
                      <TableCell key={cell.id}>
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext()
                        )}
                      </TableCell>
                    ))}
                  </TableRow>
                ))
              ) : (
                <TableRow>
                  <TableCell
                    colSpan={columns.length}
                    className="h-24 text-center"
                  >
                    No results.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
          {hasMoreRows && (
            <div className="text-center py-4 text-sm text-muted-foreground">
              Showing {displayedRows} of {totalRows} rows. Scroll down to load
              more...
            </div>
          )}
        </div>
      </div>
      {totalRows > 0 && (
        <div className="text-xs text-muted-foreground mt-2 px-2">
          Total: {totalRows} rows | Displayed:{' '}
          {Math.min(displayedRows, totalRows)} rows
        </div>
      )}
    </div>
  );
};

function DataframeElement({ element }: { element: IDataframeElement }) {
  const { data, isLoading, error } = useFetch(element.url || null);

  const jsonData = useMemo(() => {
    if (!data) return null;
    try {
      const parsed = typeof data === 'string' ? JSON.parse(data) : data;
      return parsed;
    } catch (e) {
      console.error('Failed to parse dataframe data:', e);
      return null;
    }
  }, [data]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-full w-full bg-muted min-h-[400px]">
        <Loader />
      </div>
    );
  }

  if (error) {
    return <Alert variant="error">{error.message}</Alert>;
  }

  if (!jsonData) {
    return <Alert variant="error">Failed to load dataframe data</Alert>;
  }

  return <_DataframeElement data={jsonData} />;
}

export default DataframeElement;
