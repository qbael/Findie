import { useState } from "react";
import { ApiError, formatDate, pageNumber, write, type CustodyEvent, type Item, type Page } from "../../shared/lib/api";
import { directReturnInput } from "../items/itemForm";
import { useAction, useResource } from "../../shared/hooks/hooks";
import { EmptyState, ErrorNotice, Icon, ItemSummary, Loading, PageHeader, Pagination } from "../../shared/components/ui";

export function CustodyHistory({ id }: { id: string }) {
  const page = pageNumber(new URLSearchParams(window.location.search).get("page"));
  const events = useResource<Page<CustodyEvent>>(`/api/items/${id}/custody-events?page=${page}&pageSize=20`);
  const labels: Record<string, string> = { registered: "Đăng ký món đồ", received: "Hub đã tiếp nhận", returned: "Đã trao trả cho chủ sở hữu" };
  if (events.error instanceof ApiError && events.error.status === 404) {
    return (
      <EmptyState title="Không tìm thấy lịch sử bàn giao" icon="document">
        <p>Món đồ này không tồn tại hoặc bạn không có quyền xem thông tin lưu chuyển.</p>
        <a className="button" href="/posts">
          Về bài đăng của tôi
        </a>
      </EmptyState>
    );
  }
  return <>
    <PageHeader title="Lịch sử bàn giao" action={
      <a className="text-button" href="/posts"><Icon name="back" size={16} />Về bài đăng của tôi</a>
    }>
      Các lần tiếp nhận và trao trả món đồ #{id.slice(0, 8)}.
    </PageHeader>
    <ErrorNotice error={events.error} retry={events.reload} />
    {events.loading && <Loading />}
    {events.data && <section className="panel">
      {events.data.items.length ? <ol className="timeline handover-history">
        {events.data.items.map((event) => <li key={event.id}>
          <strong>{labels[event.eventKind] ?? event.eventKind}</strong>
          <p><time dateTime={event.occurredAt}>{formatDate(event.occurredAt, true)}</time></p>
        </li>)}
      </ol> : <EmptyState title="Chưa có lịch sử bàn giao"><p>Các lần tiếp nhận và trao trả sẽ hiển thị tại đây.</p></EmptyState>}
      {(events.data.totalPages > 1 || events.data.page > 1) && (
        <Pagination page={events.data.page} totalPages={events.data.totalPages} />
      )}
    </section>}
  </>;
}

export function ReturnItem({ id }: { id: string }) {
  const item = useResource<Item>(`/api/items/${id}`);
  const [note, setNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [result, setResult] = useState<CustodyEvent | null>(null);
  const action = useAction();
  if (item.loading) return <Loading />;
  if (item.error || !item.data) {
    if (item.error instanceof ApiError && item.error.status === 404) {
      return (
        <EmptyState title="Món đồ không tồn tại hoặc đã được gỡ" icon="document">
          <p>Món đồ này không tồn tại hoặc bạn không có quyền truy cập thông tin trao trả.</p>
          <a className="button" href="/posts">
            Về bài đăng của tôi
          </a>
        </EmptyState>
      );
    }
    return <ErrorNotice error={item.error} retry={item.reload} />;
  }
  const data = item.data;
  const atHub = data.custody.kind === "point";
  return (
    <>
      <PageHeader title="Xác nhận trao trả món đồ" action={
        <a className="text-button" href="/posts"><Icon name="back" size={16} />Về bài đăng của tôi</a>
      } />
      <div className="claim-layout">
        <aside className="form-sidebar"><ItemSummary item={data} /></aside>
        {result || data.lifecycle === "returned" ? (
          <section className="panel saved-panel" role="status">
            <span className="empty-icon"><Icon name="check" size={26} /></span>
            <h2>Đã ghi nhận trao trả</h2>
            {result && <p>Ghi nhận lúc {formatDate(result.occurredAt, true)}.</p>}
            <a className="button" href={`/items/${id}/history`}>Xem lịch sử bàn giao<Icon name="arrow" size={17} /></a>
          </section>
        ) : data.custody.kind === "person" ? (
          <section className="panel recovery-form">
            <h2>Trao trả qua hội thoại</h2>
            <p>Chấp thuận yêu cầu nhận đồ, hẹn gặp và ghi nhận bàn giao trong hội thoại với người nhận.</p>
            <div className="form-actions">
              <a className="button" href={`/requests?itemId=${id}`}>Xem yêu cầu của món đồ<Icon name="arrow" size={17} /></a>
            </div>
          </section>
        ) : (
          <form className="panel recovery-form handover-form" onSubmit={async (event) => {
            event.preventDefault();
            const value = await action.run(() => write<CustodyEvent>(`/api/items/${id}/return`,
              directReturnInput(data.custody.kind, data.rowVersion, note, confirmed)));
            if (value) setResult(value);
          }}>
            <div>
              <h2>Ghi nhận bàn giao</h2>
              <p>Hoàn tất bước này sau khi đối chiếu và giao món đồ trực tiếp cho người nhận.</p>
            </div>
            <label>
              Ghi chú xác minh <span className="field-hint">{atHub ? "(bắt buộc tại Hub)" : "(không bắt buộc)"}</span>
              <textarea rows={3} value={note} maxLength={2000} required={atHub} placeholder="Ví dụ: Đã đối chiếu đặc điểm riêng của món đồ."
                disabled={action.busy} onChange={(event) => setNote(event.target.value)} />
            </label>
            <label className="checkbox-field">
              <input type="checkbox" required checked={confirmed} disabled={action.busy} onChange={(event) => setConfirmed(event.target.checked)} />
              Tôi đã xác minh người nhận và giao món đồ trực tiếp.
            </label>
            <ErrorNotice error={action.error} retry={() => {
              action.setError(null);
              item.reload();
            }} />
            <div className="form-actions recovery-actions">
              <button className="button" disabled={action.busy || !confirmed || (atHub && !note.trim())}>
                {action.busy ? "Đang ghi nhận…" : "Xác nhận đã trao trả"}<Icon name="check" size={17} />
              </button>
            </div>
          </form>
        )}
      </div>
    </>
  );
}
