import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  custodyLabels,
  formatDate,
  pageNumber,
  write,
  type Claim,
  type Conversation,
  type Intake,
  type Item,
  type Message,
  type Page,
  type Point,
  type QuestionSet,
} from "../../shared/lib/api";
import type { UserProfile } from "../account/auth";
import { useMessages } from "./useMessages";
import { useAction, useResource } from "../../shared/hooks/hooks";
import {
  Badge,
  ConfirmDialog,
  EmptyState,
  ErrorNotice,
  Icon,
  ItemPhoto,
  ItemSummary,
  Loading,
  Notice,
  PageHeader,
  Pagination,
  SafetyNote,
} from "../../shared/components/ui";

function LinkedItem({ id }: { id: string }) {
  const item = useResource<Item>(`/api/items/${id}`);
  return item.data ? (
    <ItemSummary item={item.data} />
  ) : (
    <a className="text-button" href={`/items/${id}`}>
      Món đồ #{id.slice(0, 8)}
      <Icon name="arrow" size={15} />
    </a>
  );
}

function claimNextStep(claim: Claim, reviewer: boolean) {
  if (claim.stale) return "Món đồ đã đổi nơi giữ hoặc không còn chờ người nhận. Bạn vẫn có thể xem lại yêu cầu.";
  if (claim.status === "pending") {
    return reviewer
      ? "Đối chiếu câu trả lời với món đồ bạn đang giữ."
      : "Người giữ sẽ đối chiếu thông tin bạn đã gửi.";
  }
  if (claim.status === "approved" && claim.conversationId) {
    return "Hai bên có thể nhắn tin để hẹn thời gian và địa điểm trao trả.";
  }
  if (claim.status === "rejected") return "Yêu cầu đã kết thúc. Bạn có thể xem lại kết quả.";
  return "Xem kết quả đối chiếu trong chi tiết yêu cầu.";
}

export function ClaimItem({ id }: { id: string }) {
  const item = useResource<Item>(`/api/items/${id}`);
  const questions = useResource<QuestionSet>(
    item.data?.canClaim ? `/api/items/${id}/verification-questions` : null,
  );
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const action = useAction();
  if (item.loading || questions.loading) return <Loading />;
  if (item.error || questions.error)
    return (
      <ErrorNotice
        error={item.error ?? questions.error}
        retry={() => {
          item.reload();
          questions.reload();
        }}
      />
    );
  if (!item.data) return null;
  if (!item.data.canClaim)
    return (
      <EmptyState title="Không thể gửi yêu cầu nhận đồ" icon="document">
        <p>
          Chỉ có thể yêu cầu nhận món đồ do người khác đăng và giữ, đang được
          công khai và chưa trao trả.
        </p>
        <a className="button" href={`/items/${id}`}>
          Xem lại món đồ
        </a>
      </EmptyState>
    );
  if (!questions.data) return null;
  return (
    <>
      <PageHeader
        title="Gửi yêu cầu nhận đồ"
        action={<a className="text-button" href={`/items/${id}`}><Icon name="back" size={16} />Về trang món đồ</a>}
      >
        Mô tả những chi tiết bạn nhớ để người giữ nhận ra món đồ của bạn.
      </PageHeader>
      <div className="claim-layout">
        <aside className="form-sidebar">
          <ItemSummary item={item.data} />
        </aside>
        <form
          className="panel claim-form recovery-form"
          onSubmit={async (event) => {
            event.preventDefault();
            const result = await action.run(() =>
              write<Claim>(`/api/items/${id}/claims`, {
                contentVersion: questions.data!.contentVersion,
                answers: questions.data!.questions.map((question) => ({
                  slot: question.slot,
                  answerText: answers[question.slot]?.trim() || null,
                })),
              }),
            );
            if (result) window.location.assign(`/claims/${result.id}`);
          }}
        >
          <h2>Câu hỏi xác minh</h2>
          <p className="muted">Câu trả lời được gửi riêng để người giữ đối chiếu. Khi yêu cầu được chấp thuận, bạn có thể nhắn tin hẹn nhận đồ.</p>
          {questions.data.questions.length ? (
            <>
              <p className="field-hint">Bạn có thể bỏ qua câu hỏi nếu chưa nhớ rõ.</p>
              {questions.data.questions.map((question) => (
                <label className="answer-field" key={question.slot}>
                  <span>{question.questionText}</span>
                  <textarea
                    rows={3}
                    maxLength={2000}
                    value={answers[question.slot] ?? ""}
                    onChange={(event) =>
                      setAnswers((values) => ({
                        ...values,
                        [question.slot]: event.target.value,
                      }))
                    }
                    placeholder="Nhập chi tiết mà bạn còn nhớ…"
                  />
                </label>
              ))}
            </>
          ) : (
            <Notice>
              Người giữ không đặt câu hỏi xác minh. Bạn vẫn có thể gửi yêu cầu
              nhận đồ và chờ đối chiếu.
            </Notice>
          )}
          <ErrorNotice
            error={action.error}
            retry={
              action.error instanceof ApiError && action.error.status === 409
                ? () => {
                    setAnswers({});
                    item.reload();
                    questions.reload();
                    action.setError(null);
                  }
                : undefined
            }
          />
          <div className="form-actions recovery-actions">
            <button
              className="button"
              disabled={action.busy || item.data.lifecycle !== "active"}
            >
              {action.busy ? "Đang gửi yêu cầu…" : "Gửi yêu cầu nhận đồ"}
              <Icon name="send" size={17} />
            </button>
          </div>
        </form>
      </div>
    </>
  );
}

export function Requests({
  user,
  onSeen,
}: {
  user: UserProfile;
  onSeen?: () => void;
}) {
  useEffect(() => {
    onSeen?.();
  }, [onSeen]);
  const query = new URLSearchParams(window.location.search);
  const page = pageNumber(query.get("page"));
  const itemId = query.get("itemId");
  const filter = new URLSearchParams({ page: String(page), pageSize: "10" });
  if (itemId) filter.set("itemId", itemId);
  const claims = useResource<Page<Claim>>(`/api/claims?${filter}`);
  return (
    <>
      <PageHeader
        title="Yêu cầu trao trả"
        action={itemId ? (
          <a className="button button-secondary" href="/requests">Xem tất cả yêu cầu</a>
        ) : (
          <a className="button button-secondary" href="/messages"><Icon name="chat" size={17} />Tin nhắn trao trả</a>
        )}
      >
        {itemId ? "Các yêu cầu nhận món đồ bạn đã chọn." : "Theo dõi yêu cầu bạn đã gửi và xử lý yêu cầu từ người tìm đồ."}
      </PageHeader>
      <ErrorNotice error={claims.error} retry={claims.reload} />
      {claims.loading && <Loading />}
      {claims.data && (
        <>
          {claims.data.items.length ? (
            <div className="requests-list">
              {claims.data.items.map((claim) => {
                const reviewer = claim.reviewerUserId === user.id;
                const needsReview = reviewer && claim.status === "pending" && !claim.stale;
                return (
                  <article className={`panel request-card${needsReview ? " request-card-review" : ""}`} key={claim.id}>
                    <div className="request-card-top">
                      <div>
                        <strong>{reviewer ? "Yêu cầu gửi đến bạn" : "Yêu cầu bạn đã gửi"}</strong>
                        <time dateTime={claim.createdAt}>{formatDate(claim.createdAt, true)}</time>
                      </div>
                      <Badge value={claim.stale ? "neutral" : claim.status}>
                        {claim.stale ? "Đã đóng" : needsReview ? "Cần bạn xét duyệt" : undefined}
                      </Badge>
                    </div>
                    <LinkedItem id={claim.itemId} />
                    <p className="request-next-step">{claimNextStep(claim, reviewer)}</p>
                    <div className="card-actions">
                      <a
                        className={needsReview ? "button" : "button button-secondary"}
                        href={`/claims/${claim.id}`}
                      >
                        {needsReview ? "Xét duyệt yêu cầu" : "Xem chi tiết"}
                        <Icon name="arrow" size={16} />
                      </a>
                      {claim.conversationId && (
                        <a
                          className={claim.stale ? "button button-secondary" : "button"}
                          href={`/messages?conversation=${claim.conversationId}`}
                        >
                          <Icon name="chat" size={16} />
                          {claim.stale ? "Xem hội thoại" : "Hẹn trao trả"}
                        </a>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          ) : (
            <EmptyState title={itemId ? "Món đồ này chưa có yêu cầu" : "Bạn chưa có yêu cầu trao trả"} icon="document">
              <p>
                {itemId
                  ? "Khi có người gửi yêu cầu nhận món đồ này, bạn có thể xét duyệt tại đây."
                  : "Yêu cầu bạn gửi và yêu cầu nhận đồ gửi đến bạn sẽ xuất hiện ở đây."}
              </p>
              {!itemId && <a className="button" href="/search">
                Tìm đồ thất lạc
                <Icon name="search" size={17} />
              </a>}
            </EmptyState>
          )}
          {(claims.data.totalPages > 1 || claims.data.page > 1) && (
            <Pagination page={claims.data.page} totalPages={claims.data.totalPages} />
          )}
        </>
      )}
    </>
  );
}

export function ClaimDetail({ id, user }: { id: string; user: UserProfile }) {
  const claim = useResource<Claim>(`/api/claims/${id}`);
  const [note, setNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const action = useAction();
  async function decide(decision: "approved" | "rejected") {
    const result = await action.run(() =>
      write<Claim>(`/api/claims/${id}/decision`, {
        decision,
        note: note.trim() || null,
      }),
    );
    if (result) claim.reload();
    return Boolean(result);
  }
  if (claim.loading) return <Loading />;
  if (!claim.data)
    return <ErrorNotice error={claim.error} retry={claim.reload} />;
  const data = claim.data;
  const reviewer = data.reviewerUserId === user.id;
  const canDecide = reviewer && data.status === "pending" && !data.stale;
  return (
    <>
      <PageHeader
        title={canDecide ? "Xét duyệt yêu cầu nhận đồ" : "Chi tiết yêu cầu nhận đồ"}
        action={<a className="text-button" href="/requests"><Icon name="back" size={16} />Về danh sách yêu cầu</a>}
      >
        Gửi lúc {formatDate(data.createdAt, true)}
      </PageHeader>
      <div className="claim-layout">
        <aside className="form-sidebar">
          <LinkedItem id={data.itemId} />
        </aside>
        <div className="form-sidebar">
          <section className="panel recovery-status">
            <div>
              <div className="recovery-status-badges">
                {(data.status !== "pending" || !data.stale) && (
                  <Badge value={data.status}>{canDecide ? "Cần bạn xét duyệt" : undefined}</Badge>
                )}
                {data.stale && <Badge value="neutral">Đã đóng</Badge>}
              </div>
              <p>{claimNextStep(data, reviewer)}</p>
              {data.decidedAt && (
                <time dateTime={data.decidedAt}>Cập nhật lúc {formatDate(data.decidedAt, true)}</time>
              )}
            </div>
            {data.conversationId && (
              <a className={data.stale ? "button button-secondary" : "button"} href={`/messages?conversation=${data.conversationId}`}>
                <Icon name="chat" size={18} />
                {data.stale ? "Xem hội thoại" : "Hẹn trao trả"}
              </a>
            )}
          </section>
          <section className="panel claim-form recovery-form">
            <h2>{reviewer ? "Câu trả lời của người yêu cầu" : "Thông tin bạn đã gửi"}</h2>
            {data.answers.length ? (
              data.answers.map((answer) => (
                <div className="answer-review" key={answer.slot}>
                  <h3>{answer.questionText}</h3>
                  <p className="preserve-lines">{answer.answerText || "Chưa có câu trả lời."}</p>
                </div>
              ))
            ) : (
              <Notice>
                Yêu cầu này không có câu hỏi xác minh. Hai bên có thể đối chiếu trực tiếp trước khi bàn giao.
              </Notice>
            )}
            {data.decisionNote && (
              <Notice tone={data.status === "rejected" ? "warning" : "info"}>
                <strong>Ghi chú từ người giữ</strong>
                <p className="preserve-lines">{data.decisionNote}</p>
              </Notice>
            )}
          </section>
          {canDecide && (
            <section className="panel recovery-form">
              <h2>Phản hồi yêu cầu</h2>
              <form
                id="claim-decision-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  if (confirmed) void decide("approved");
                }}
              >
                <label>
                  Ghi chú cho người yêu cầu <span className="field-hint">(không bắt buộc)</span>
                  <textarea
                    rows={3}
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                    maxLength={2000}
                    placeholder="Ghi lại kết quả đối chiếu nếu cần…"
                    disabled={action.busy}
                  />
                </label>
                <label className="checkbox-field">
                  <input
                    type="checkbox"
                    required
                    checked={confirmed}
                    disabled={action.busy}
                    onChange={(event) => setConfirmed(event.target.checked)}
                  />
                  Tôi đã kiểm tra thông tin xác minh với món đồ đang giữ.
                </label>
                <ErrorNotice error={action.error} />
              </form>
              <div className="form-actions recovery-actions">
                <ConfirmDialog
                  trigger="Từ chối yêu cầu"
                  title="Từ chối yêu cầu nhận đồ?"
                  confirmLabel="Xác nhận từ chối"
                  busy={action.busy}
                  onConfirm={() => decide("rejected")}
                >
                  <p>Người yêu cầu sẽ thấy kết quả và ghi chú bạn đã nhập.</p>
                  <ErrorNotice error={action.error} />
                </ConfirmDialog>
                <button className="button" type="submit" form="claim-decision-form" disabled={action.busy || !confirmed}>
                  <Icon name="check" size={17} />
                  {action.busy ? "Đang lưu…" : "Chấp thuận yêu cầu"}
                </button>
              </div>
            </section>
          )}
        </div>
      </div>
    </>
  );
}

export function MyPosts() {
  const query = new URLSearchParams(window.location.search);
  const page = pageNumber(query.get("page"));
  const managed = query.get("scope") === "managed";
  const items = useResource<Page<Item>>(
    `/api/items?scope=${managed ? "managed" : "mine"}&page=${page}&pageSize=10`,
  );
  const action = useAction();
  const deleteDialog = useRef<HTMLDialogElement>(null);
  const [deleteTarget, setDeleteTarget] = useState<Item | null>(null);
  useEffect(() => {
    if (deleteTarget && !deleteDialog.current?.open) deleteDialog.current?.showModal();
  }, [deleteTarget]);

  async function publication(item: Item) {
    const result = await action.run(() =>
      write<Item>(
        `/api/items/${item.id}/publication`,
        {
          rowVersion: item.rowVersion,
          state: item.publicationState === "published" ? "hidden" : "published",
        },
        "PUT",
      ),
    );
    if (result) items.reload();
  }
  async function deletePost(item: Item) {
    const deleted = await action.run(async () => {
      await write<void>(
        `/api/items/${item.id}`,
        { rowVersion: item.rowVersion },
        "DELETE",
      );
      return true;
    });
    if (deleted) {
      if (page > 1 && items.data?.items.length === 1) {
        query.set("page", String(page - 1));
        window.location.assign(`${window.location.pathname}?${query}`);
      } else items.reload();
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="Cảm ơn bạn đã giữ gìn và sẻ chia"
        title={managed ? "Đồ đang quản lý" : "Bài đăng của tôi"}
        action={
          <a className="button" href="/post">
            <Icon name="plus" size={17} />
            Đăng tin mới
          </a>
        }
      >
        Quản lý thông tin, duyệt ảnh và kết nối người đang tìm lại món đồ.
      </PageHeader>
      <nav className="posts-nav" aria-label="Điều hướng bài đăng">
        <a
          className="button button-secondary"
          href="/posts"
          aria-current={!managed ? "page" : undefined}
        >
          Bài đăng của tôi
        </a>
        <a
          className="button button-secondary"
          href="/posts?scope=managed"
          aria-current={managed ? "page" : undefined}
        >
          Đồ đang quản lý
        </a>
        <a className="button button-secondary" href="/intakes">
          Theo dõi tiếp nhận
          <Icon name="arrow" size={16} />
        </a>
      </nav>
      {managed && <Notice>Thao tác tại Hub cần quyền tiếp nhận hoặc trao trả tương ứng được cấp cho tài khoản của bạn.</Notice>}
      <div className="posts-layout">
        <section>
          <ErrorNotice error={items.error} retry={items.reload} />
          <ErrorNotice error={action.error} retry={items.reload} />
          {items.loading && <Loading />}
          {items.data && (
            <>
              {items.data.items.length ? (
                <div className="posts-list">
                  {items.data.items.map((item) => (
                    <article className="panel managed-item" key={item.id}>
                      <div className="managed-item-top">
                        <span className="eyebrow">
                          #{item.id.slice(0, 8)} · {formatDate(item.createdAt)}
                        </span>
                        <Badge
                          value={
                            item.lifecycle === "returned"
                              ? "returned"
                              : item.publicationState
                          }
                        />
                      </div>
                      <div className="managed-item-body">
                        <a href={`/items/${item.id}`}>
                          <ItemPhoto item={item} showPending />
                        </a>
                        <div>
                          <Badge value={item.custody.kind}>
                            {custodyLabels[item.custody.kind]}
                          </Badge>
                          <h2>
                            <a href={`/items/${item.id}`}>{item.title}</a>
                          </h2>
                          {item.pendingImageUrl && (
                            <Badge value="needs_review">Ảnh chờ duyệt</Badge>
                          )}
                          <p className="item-location">
                            <Icon name="pin" size={16} />
                            {item.foundArea}
                          </p>
                          {item.custody.kind === "point" && (
                            <p className="muted">
                              Đang được bảo quản tại{" "}
                              {item.custody.name ??
                                item.custody.displayName ??
                                "Findie Hub"}
                              .
                            </p>
                          )}
                        </div>
                      </div>
                      <div className="card-actions">
                        {item.lifecycle === "active" &&
                          (item.custody.kind !== "point" || managed) && (
                            <>
                              <a
                                className="button button-secondary"
                                href={`/items/${item.id}/edit`}
                              >
                                Chỉnh sửa tin
                              </a>
                              <a
                                className="button button-secondary"
                                href={`/items/${item.id}/review`}
                              >
                                <Icon name="eye" size={16} />
                                {item.images.length || item.pendingImageUrl
                                  ? "Duyệt ảnh"
                                  : "Thêm & duyệt ảnh"}
                              </a>
                              {item.custody.kind === "person" && (
                                <>
                                  <a
                                    className="button button-secondary"
                                    href={`/requests?itemId=${item.id}`}
                                  >
                                    <Icon name="document" size={16} />
                                    Xem yêu cầu
                                  </a>
                                  <a
                                    className="text-button"
                                    href={`/items/${item.id}/transfer`}
                                  >
                                    <Icon name="building" size={16} />
                                    Gửi vào Hub
                                  </a>
                                </>
                              )}
                              {item.custody.kind === "external" && (
                                <>
                                  <a
                                    className="button button-secondary"
                                    href={`/items/${item.id}/return`}
                                  >
                                    Xác nhận trao trả
                                  </a>
                                  <a
                                    className="text-button"
                                    href={`/items/${item.id}/transfer`}
                                  >
                                    Chuyển vào Hub
                                  </a>
                                </>
                              )}
                              {item.custody.kind === "point" && managed && (
                                <a
                                  className="button button-secondary"
                                  href={`/items/${item.id}/return`}
                                >
                                  Xác nhận trao trả tại Hub
                                </a>
                              )}
                              {(item.publicationState === "published" ||
                                item.images.length > 0) && (
                                <button
                                  className="text-button"
                                  type="button"
                                  disabled={action.busy}
                                  onClick={() => void publication(item)}
                                >
                                  {item.publicationState === "published"
                                    ? "Ẩn tin"
                                    : "Công khai tin"}
                                </button>
                              )}
                            </>
                          )}
                        {item.canDelete && (
                          <button
                            className="text-button danger-text"
                            type="button"
                            disabled={action.busy}
                            onClick={() => setDeleteTarget(item)}
                          >
                            Xóa bài đăng
                          </button>
                        )}
                        <a className="text-button" href={`/items/${item.id}`}>
                          Xem chi tiết
                          <Icon name="arrow" size={15} />
                        </a>
                        <a className="text-button" href={`/items/${item.id}/history`}>Lịch sử bàn giao<Icon name="clock" size={15} /></a>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <EmptyState title="Chưa có bài đăng nào">
                  <p>
                    Nhặt được một món đồ? Đăng tin để giúp món đồ tìm về đúng
                    chủ.
                  </p>
                  <a className="button" href="/post">
                    Đăng tin nhặt được
                    <Icon name="plus" size={17} />
                  </a>
                </EmptyState>
              )}
              <Pagination page={items.data.page} totalPages={items.data.totalPages} />
            </>
          )}
        </section>
        <aside>
          <section className="panel hub-help">
            <span className="empty-icon">
              <Icon name="building" size={28} />
            </span>
            <p className="eyebrow">Có Findie Hub đồng hành</p>
            <h2>Bận rộn và chưa tiện tự trao trả?</h2>
            <p>
              Gửi đề nghị bàn giao món đồ vào một điểm tiếp nhận. Nhân viên sẽ
              xác nhận khi nhận món đồ thực tế tại quầy.
            </p>
            <a className="button button-secondary" href="/hubs">
              Tìm điểm tiếp nhận
              <Icon name="arrow" size={16} />
            </a>
          </section>
          <SafetyNote />
        </aside>
      </div>
      <dialog
        ref={deleteDialog}
        className="confirm-dialog"
        aria-labelledby="delete-post-title"
        aria-describedby="delete-post-warning"
        onClose={() => setDeleteTarget(null)}
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!deleteTarget || action.busy) return;
            deleteDialog.current?.close();
            void deletePost(deleteTarget);
          }}
        >
          <h2 id="delete-post-title">Xóa bài đăng “{deleteTarget?.title}”?</h2>
          <p id="delete-post-warning">
            Không thể khôi phục bài đăng sau khi xóa. Lịch sử yêu cầu nhận đồ,
            hội thoại và bàn giao vẫn được lưu giữ.
          </p>
          <div className="form-actions">
            <button className="button button-secondary" type="button" onClick={() => deleteDialog.current?.close()}>
              Hủy
            </button>
            <button className="button button-secondary danger-text" type="submit">
              Xác nhận xóa bài đăng
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

export function TransferItem({ id }: { id: string }) {
  const item = useResource<Item>(`/api/items/${id}`);
  const points = useResource<Point[]>("/api/reception-points");
  const [selected, setSelected] = useState("");
  const [result, setResult] = useState<Intake | null>(null);
  const action = useAction();
  if (item.loading || points.loading) return <Loading />;
  if (item.error || points.error)
    return (
      <ErrorNotice
        error={item.error ?? points.error}
        retry={() => {
          item.reload();
          points.reload();
        }}
      />
    );
  if (!item.data || !points.data) return null;
  const availablePoints = points.data.filter((point) => point.id !== item.data!.custody.pointId);
  return (
    <>
      <PageHeader
        eyebrow="Thêm một nơi an tâm giữ hộ"
        title="Gửi đồ vào điểm tiếp nhận Findie Hub"
      >
        Chọn điểm tiếp nhận, gửi đề nghị rồi mang món đồ đến bàn giao tại quầy.
      </PageHeader>
      <Notice tone="warning">
        <strong>Nơi giữ chỉ thay đổi khi Hub xác nhận đã nhận đồ.</strong>
        <p>
          Gửi đề nghị không thay thế việc bàn giao thực tế. Hãy bảo quản món đồ
            tại nơi giữ hiện tại trong thời gian chờ tiếp nhận.
        </p>
      </Notice>
      <ItemSummary item={item.data} />
      {result ? (
        <section className="panel saved-panel">
          <span className="empty-icon">
            <Icon name="check" size={30} />
          </span>
          <h2>Đã gửi đề nghị tiếp nhận</h2>
          <Badge value={result.status} />
          <p>
            Mang món đồ đến{" "}
            {points.data.find((point) => point.id === selected)?.name} để nhân
            viên kiểm tra và xác nhận.
          </p>
          <a className="button" href="/posts">
            Về bài đăng của tôi
            <Icon name="arrow" size={17} />
          </a>
          <a className="text-button" href={`/intakes/${result.id}`}>Theo dõi đề nghị tiếp nhận<Icon name="arrow" size={16} /></a>
        </section>
      ) : (
        <form
          className="transfer-layout"
          onSubmit={async (event) => {
            event.preventDefault();
            const value = await action.run(() =>
              write<Intake>(`/api/items/${id}/intake-requests`, {
                targetPointId: selected,
                rowVersion: item.data!.rowVersion,
              }),
            );
            if (value) setResult(value);
          }}
        >
          <section className="panel">
            <div className="panel-title">
              <h2>Chọn điểm tiếp nhận</h2>
              <Icon name="building" size={23} />
            </div>
            {availablePoints.length ? (
              availablePoints.map((point) => (
                <label
                  className={`choice-card point-choice${selected === point.id ? " selected" : ""}`}
                  key={point.id}
                >
                  <input
                    type="radio"
                    name="point"
                    required
                    value={point.id}
                    checked={selected === point.id}
                    onChange={() => setSelected(point.id)}
                  />
                  <span>
                    <strong>{point.name}</strong>
                    <small>{point.publicAddress}</small>
                    {point.directions && <small>{point.directions}</small>}
                  </span>
                </label>
              ))
            ) : (
              <EmptyState title="Chưa có điểm tiếp nhận">
                <p>
                  Vui lòng quay lại sau. Bạn vẫn có thể tự giữ và trao trả món
                  đồ.
                </p>
              </EmptyState>
            )}
          </section>
          <aside className="panel">
            <p className="eyebrow">Tại quầy tiếp nhận</p>
            <h2>Ba bước bàn giao</h2>
            <ol className="timeline">
              <li>
                <strong>Mang theo món đồ</strong>
                <p>Xuất trình bài đăng để nhân viên tìm hồ sơ.</p>
              </li>
              <li>
                <strong>Đối chiếu tình trạng</strong>
                <p>Nhân viên kiểm tra món đồ và nơi giữ hiện tại.</p>
              </li>
              <li>
                <strong>Xác nhận đã tiếp nhận</strong>
                <p>
                  Sau khi nhận thực tế, hệ thống mới ghi nhận Hub là nơi giữ.
                </p>
              </li>
            </ol>
            <ErrorNotice error={action.error} retry={item.reload} />
            <button
              className="button button-wide"
              disabled={
                !selected ||
                action.busy ||
                item.data.lifecycle !== "active"
              }
            >
              {action.busy ? "Đang gửi đề nghị…" : "Gửi đề nghị tiếp nhận"}
              <Icon name="send" size={17} />
            </button>
            <a className="text-button" href="/posts">
              Quay lại bài đăng
            </a>
          </aside>
        </form>
      )}
    </>
  );
}

export function Messages({
  user,
  unreadByConversation = {},
  onReadConversation,
}: {
  user: UserProfile;
  unreadByConversation?: Record<string, number>;
  onReadConversation?: (id: string, seq?: number) => void;
}) {
  const query = new URLSearchParams(window.location.search);
  const page = pageNumber(query.get("page"));
  const conversations = useResource<Page<Conversation>>(
    `/api/conversations?page=${page}&pageSize=15`,
  );
  const selectedId =
    query.get("conversation") || conversations.data?.items[0]?.id;
  const conversation = useResource<Conversation>(
    selectedId ? `/api/conversations/${encodeURIComponent(selectedId)}` : null,
  );
  return (
    <>
      <PageHeader title="Tin nhắn trao trả" action={
        <a className="button button-secondary" href="/requests"><Icon name="document" size={17} />Xem yêu cầu trao trả</a>
      }>
        Hẹn thời gian và địa điểm để hai bên gặp nhau và nhận lại đồ.
      </PageHeader>
      <div className="messenger">
        <aside className="conversation-list">
          <div className="panel-title">
            <h2>Hội thoại của bạn</h2>
            <Icon name="chat" size={21} />
          </div>
          <ErrorNotice
            error={conversations.error}
            retry={conversations.reload}
          />
          {conversations.loading && !conversations.data && <Loading />}
          {conversations.data?.items.map((chat) => {
            const unread = unreadByConversation[chat.id] ?? 0;
            return (
              <a
                key={chat.id}
                className={`conversation-link${chat.id === selectedId ? " selected" : ""}`}
                href={`/messages?conversation=${chat.id}&page=${page}`}
                aria-current={chat.id === selectedId ? "page" : undefined}
                onClick={() => onReadConversation?.(chat.id)}
              >
                <span className="avatar">
                  <Icon name="chat" size={19} />
                </span>
                <div>
                  <strong title={chat.itemTitle ?? undefined}>{chat.itemTitle ?? `Món đồ #${chat.itemId.slice(0, 8)}`}</strong>
                  <small>
                    {chat.canSend ? "Có thể hẹn trao trả" : "Chỉ đọc"}
                  </small>
                </div>
                {unread > 0 && (
                  <span className="unread-badge" aria-label={`${unread} tin nhắn chưa đọc`}>
                    {unread > 99 ? "99+" : unread}
                  </span>
                )}
                <Icon name="arrow" size={15} />
              </a>
            );
          })}
          {conversations.data && !conversations.data.items.length && (
            <p className="conversation-empty">
              {page > 1 ? "Trang này không còn hội thoại." : "Hội thoại sẽ xuất hiện khi yêu cầu nhận đồ được chấp thuận."}
            </p>
          )}
          {conversations.data && (conversations.data.totalPages > 1 || conversations.data.page > 1) && (
            <Pagination page={conversations.data.page} totalPages={conversations.data.totalPages} compact />
          )}
        </aside>
        <section className="conversation-main">
          <ErrorNotice error={conversation.error} retry={conversation.reload} />
          {conversation.data ? (
            <MessageThread
              key={conversation.data.id}
              chat={conversation.data}
              user={user}
              onRefresh={() => {
                conversation.reload();
                conversations.reload();
              }}
              onReadConversation={onReadConversation}
            />
          ) : conversation.loading ? (
            <Loading />
          ) : (
            !conversation.error && (
              <EmptyState title="Chưa có hội thoại để mở" icon="chat">
                <p>Vào trang yêu cầu để theo dõi kết quả xác minh.</p>
              </EmptyState>
            )
          )}
        </section>
      </div>
    </>
  );
}

function MessageThread({
  chat,
  user,
  onRefresh,
  onReadConversation,
}: {
  chat: Conversation;
  user: UserProfile;
  onRefresh: () => void;
  onReadConversation?: (id: string, seq?: number) => void;
}) {
  const item = useResource<Item>(`/api/items/${chat.itemId}`);
  const incoming = useMessages(chat.id, chat.itemId, user.id, onReadConversation, () => {
    onRefresh();
    item.reload();
  });
  const { messages, addMessage } = incoming;
  const history = useRef<HTMLDivElement>(null);
  const [draft, setDraft] = useState("");
  const [handedOver, setHandedOver] = useState(false);
  const pending = useRef<{ body: string; id: string } | null>(null);
  const action = useAction();
  const handover = useAction();
  const returned = handedOver || item.data?.lifecycle === "returned";
  const canSend = chat.canSend && !returned;
  useEffect(() => {
    history.current?.scrollTo(0, history.current.scrollHeight);
  }, [messages.length]);
  async function send(event: FormEvent) {
    event.preventDefault();
    const body = draft.trim();
    if (!body || !canSend) return;
    if (pending.current?.body !== body)
      pending.current = { body, id: crypto.randomUUID() };
    const sent = await action.run(() =>
      write<Message>(`/api/conversations/${chat.id}/messages`, {
        body,
        clientMessageId: pending.current!.id,
      }),
    );
    if (sent) {
      addMessage(sent);
      setDraft("");
      pending.current = null;
      incoming.reload();
    }
  }
  return (
    <>
      <div className="chat-heading">
        <div>
          <h2>{item.data?.title ?? chat.itemTitle ?? `Món đồ #${chat.itemId.slice(0, 8)}`}</h2>
          <div className="chat-heading-meta">
            <Badge value={returned ? "returned" : canSend ? "approved" : "neutral"}>
              {returned ? "Đã trao trả" : canSend ? "Có thể hẹn trao trả" : "Chỉ đọc"}
            </Badge>
            <a href={`/claims/${chat.id}`}>Xem yêu cầu</a>
          </div>
        </div>
        <button
          className="icon-button"
          aria-label="Cập nhật hội thoại"
          type="button"
          onClick={() => {
            incoming.reload();
            item.reload();
            onRefresh();
          }}
        >
          <Icon name="refresh" size={19} />
        </button>
      </div>
      {canSend && <div className="chat-notice">
        <Icon name="shield" size={18} />
        <p>
          Hẹn ở nơi công cộng, đối chiếu món đồ khi gặp và tránh chuyển tiền trước.
        </p>
      </div>}
      <div
        className="message-history"
        ref={history}
        aria-label="Nội dung hội thoại"
        aria-busy={incoming.loading}
        aria-live="polite"
      >
        <ErrorNotice error={incoming.error} retry={incoming.reload} />
        {!messages.length && incoming.loading && <Loading />}
        {!messages.length && !incoming.loading && !incoming.error && (
          <div className="chat-welcome">
            <Icon name="chat" size={32} />
            <h3>{canSend ? "Bạn có thể gửi lời nhắn đầu tiên" : "Hội thoại này chưa có tin nhắn"}</h3>
            {canSend && <p>Thử đề xuất một địa điểm công cộng và thời gian bạn có thể gặp.</p>}
          </div>
        )}
        {messages.map((message) => (
          <article
            key={message.id}
            className={`message${message.senderUserId === user.id ? " message-mine" : ""}`}
          >
            <span className="message-sender">
              {message.senderUserId === user.id ? "Bạn" : message.senderUserId === chat.reviewerUserId ? "Người giữ đồ" : "Người nhận đồ"}
            </span>
            <p>{message.body}</p>
            <time dateTime={message.createdAt}>
              {formatDate(message.createdAt, true)}
            </time>
          </article>
        ))}

      </div>
      {!canSend && (
        <div className="chat-closed" role="status">
          <Icon name={returned ? "check" : "lock"} size={18} />
          <p>{returned ? "Đã ghi nhận bàn giao. Bạn vẫn có thể đọc lại tin nhắn." : "Hội thoại đã đóng. Bạn vẫn có thể đọc lại tin nhắn."}</p>
        </div>
      )}
      {canSend && <form className="message-composer" onSubmit={(event) => void send(event)}>
        <ErrorNotice error={action.error} />
        <label className="sr-only" htmlFor="message-body">
          Nội dung tin nhắn
        </label>
        <div>
          <textarea
            id="message-body"
            placeholder="Nhập tin nhắn…"
            rows={2}
            maxLength={4000}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            disabled={action.busy}
          />
          <button
            className="button"
            disabled={!draft.trim() || action.busy}
            type="submit"
          >
            {action.busy ? "Đang gửi…" : "Gửi"}
            <Icon name="send" size={17} />
          </button>
        </div>
      </form>}
      {chat.reviewerUserId === user.id && canSend && item.data && (
        <div className="handover-action">
          <div>
            <strong>Bàn giao món đồ</strong>
            <p>Ghi nhận sau khi bạn đã giao món đồ trực tiếp cho người nhận.</p>
          </div>
          <ConfirmDialog
            trigger={
              <>
                <Icon name="check" size={17} />
                Xác nhận đã trao trả
              </>
            }
            title="Xác nhận đã bàn giao món đồ?"
            confirmLabel="Ghi nhận đã trao trả"
            checkboxLabel="Tôi đã xác minh người nhận và giao món đồ trực tiếp."
            busy={handover.busy}
            onConfirm={async () => {
              const result = await handover.run(() =>
                write<{ id: string }>(`/api/items/${chat.itemId}/return`, {
                  rowVersion: item.data!.rowVersion,
                  confirmedPhysicalHandover: true,
                  claimId: chat.id,
                }),
              );
              if (result) {
                setHandedOver(true);
                item.reload();
                onRefresh();
                return true;
              }
              return false;
            }}
          >
            <p>
              Sau khi ghi nhận, hai bên vẫn có thể đọc lại hội thoại.
            </p>
            <ErrorNotice error={handover.error} />
          </ConfirmDialog>
        </div>
      )}
    </>
  );
}
