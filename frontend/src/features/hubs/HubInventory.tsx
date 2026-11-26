import { useState, useEffect, useRef } from "react";
import {
  api,
  formatDate,
  write,
  type CustodyEvent,
  type Item,
  type Page,
} from "../../shared/lib/api";
import { directReturnInput } from "../items/itemForm";
import { type UserProfile } from "../account/auth";
import { useAction } from "../../shared/hooks/hooks";
import { Badge, EmptyState, ErrorNotice, Icon, Loading, Pagination, useToast } from "../../shared/components/ui";

export default function HubInventory({
  user,
  selectedPointId,
}: {
  user: UserProfile;
  selectedPointId: string;
}) {
  const [page, setPage] = useState(1);
  const [searchQuery, setSearchQuery] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [lifecycleFilter, setLifecycleFilter] = useState<"all" | "active" | "returned">("active");
  const [itemsPage, setItemsPage] = useState<Page<Item> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const returnDialog = useRef<HTMLDialogElement>(null);
  const [returnItem, setReturnItem] = useState<Item | null>(null);
  const [verificationNote, setVerificationNote] = useState("");
  const [confirmedHandover, setConfirmedHandover] = useState(false);
  const handover = useAction();
  const toast = useToast();

  // Modal Chi tiết hiện vật tại chỗ
  const [inspectItem, setInspectItem] = useState<Item | null>(null);

  const loadInventory = () => {
    if (!selectedPointId) return;
    setLoading(true);
    setError(null);

    const params = new URLSearchParams({
      scope: "managed",
      pointId: selectedPointId,
      page: String(page),
      pageSize: "12",
    });
    if (appliedSearch.trim()) {
      params.set("q", appliedSearch.trim());
    }

    api<Page<Item>>(`/api/items?${params}`)
      .then((data) => setItemsPage(data))
      .catch((err) =>
        setError(
          err instanceof Error ? err : new Error("Không thể tải danh sách kho đồ."),
        ),
      )
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    setPage(1);
  }, [selectedPointId, appliedSearch, lifecycleFilter]);

  useEffect(() => {
    loadInventory();
  }, [selectedPointId, page, appliedSearch]);

  useEffect(() => {
    const dialog = returnDialog.current;
    if (returnItem && dialog && !dialog.open) dialog.showModal();
  }, [returnItem]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedSearch(searchQuery);
  };

  const handleOpenReturnModal = (item: Item) => {
    setReturnItem(item);
    setVerificationNote("");
    setConfirmedHandover(false);
    handover.setError(null);
  };

  const handleExecuteReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!returnItem) return;

    const result = await handover.run(() => {
      const payload = directReturnInput(
        returnItem.custody.kind,
        returnItem.rowVersion,
        verificationNote,
        confirmedHandover,
      );
      return write<CustodyEvent>(`/api/items/${returnItem.id}/return`, payload);
    });
    if (result) {
      returnDialog.current?.close();
      toast.success(`Đã ghi nhận trao trả món đồ “${returnItem.title}”.`);
      loadInventory();
    }
  };

  const filteredItems = itemsPage?.items.filter((item) => {
    if (lifecycleFilter === "all") return true;
    return item.lifecycle === lifecycleFilter;
  }) ?? [];

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.5rem" }}>
        <div>
          <h1 style={{ fontSize: "1.5rem", fontWeight: 700, color: "#0f172a", margin: 0 }}>
            Kho đồ lưu giữ tại trạm
          </h1>
          <p style={{ color: "#64748b", marginTop: "0.25rem", fontSize: "0.9375rem" }}>
            Quản lý hiện vật đang được lưu trữ an toàn tại trạm và thực hiện thủ tục trao trả cho chủ sở hữu.
          </p>
        </div>
        <button
          className="button button-secondary"
          type="button"
          onClick={loadInventory}
          disabled={loading}
        >
          <Icon name="refresh" size={16} />
          <span>Làm mới</span>
        </button>
      </div>

      {/* Thanh tìm kiếm & bộ lọc */}
      <div
        style={{
          display: "flex",
          gap: "1rem",
          alignItems: "center",
          flexWrap: "wrap",
          marginBottom: "1.25rem",
        }}
      >
        <form onSubmit={handleSearchSubmit} style={{ display: "flex", gap: "0.5rem", flex: 1, minWidth: 260 }}>
          <input
            type="search"
            placeholder="Tìm theo tên đồ vật, đặc điểm..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{ flex: 1, padding: "0.5rem 0.75rem", borderRadius: 8, border: "1px solid #cbd5e1" }}
          />
          <button type="submit" className="button button-secondary">
            Tìm
          </button>
          {appliedSearch && (
            <button
              type="button"
              className="button button-secondary"
              onClick={() => {
                setSearchQuery("");
                setAppliedSearch("");
              }}
            >
              Xóa tìm
            </button>
          )}
        </form>

        <div
          style={{
            display: "flex",
            gap: "0.375rem",
            background: "#ffffff",
            padding: "0.375rem",
            borderRadius: 8,
            border: "1px solid #e2e8f0",
          }}
        >
          {[
            { key: "active", label: "Đang lưu giữ" },
            { key: "returned", label: "Đã trao trả" },
            { key: "all", label: "Tất cả" },
          ].map((tab) => (
            <button
              key={tab.key}
              type="button"
              style={{
                padding: "0.375rem 0.75rem",
                borderRadius: 6,
                border: "none",
                fontSize: "0.8125rem",
                fontWeight: 600,
                cursor: "pointer",
                background: lifecycleFilter === tab.key ? "#0f172a" : "transparent",
                color: lifecycleFilter === tab.key ? "#ffffff" : "#64748b",
              }}
              onClick={() => setLifecycleFilter(tab.key as any)}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <ErrorNotice error={error} retry={loadInventory} />

      {loading && <Loading />}

      {!loading && itemsPage && (
        <>
          {filteredItems.length === 0 ? (
            <EmptyState title="Kho hiện vật trống" icon="grid">
              <p>
                {appliedSearch
                  ? `Không tìm thấy món đồ nào khớp với từ khóa "${appliedSearch}".`
                  : lifecycleFilter === "active"
                  ? "Hiện không có món đồ nào đang lưu giữ trong kho tại trạm này."
                  : "Không có món đồ nào trong danh mục này."}
              </p>
            </EmptyState>
          ) : (
            <div className="hub-inventory-grid">
              {filteredItems.map((item) => {
                const coverImage = item.images?.[0];

                return (
                  <article key={item.id} className="hub-inventory-card">
                    <div className="hub-item-thumb">
                      {coverImage ? (
                        <img src={coverImage.url} alt={item.title} loading="lazy" />
                      ) : (
                        <div style={{ color: "#64748b", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                          <Icon name="document" size={24} />
                          <span>Không có ảnh</span>
                        </div>
                      )}
                      <div className="hub-thumb-overlay">
                        <Badge value={item.lifecycle} />
                      </div>
                    </div>

                    <div className="hub-item-body">
                      <h3 className="hub-item-title">{item.title}</h3>

                      <div className="hub-item-meta">
                        <div>
                          <strong>Khu vực nhặt:</strong> {item.foundArea}
                        </div>
                        <div>
                          <strong>Nhập kho:</strong> {formatDate(item.createdAt, false)}
                        </div>
                        <div>
                          <strong>Mã món đồ:</strong> #{item.id.slice(0, 8)}
                        </div>
                      </div>

                      <div className="hub-item-actions">
                        <button
                          type="button"
                          className="button button-secondary button-small"
                          onClick={() => setInspectItem(item)}
                          style={{ flex: 1, textAlign: "center" }}
                        >
                          Xem chi tiết
                        </button>

                        {item.lifecycle === "active" && (
                          <button
                            type="button"
                            className="button button-small"
                            onClick={() => handleOpenReturnModal(item)}
                            title="Bàn giao đồ cho chủ sở hữu"
                          >
                            <Icon name="check" size={15} />
                            <span>Trao trả</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}

          {(itemsPage.totalPages > 1 || page > 1) && (
            <Pagination page={page} totalPages={itemsPage.totalPages} />
          )}
        </>
      )}

      {returnItem && (
        <dialog ref={returnDialog} className="confirm-dialog" aria-labelledby="hub-return-title"
          onClose={() => setReturnItem(null)} onCancel={(event) => { if (handover.busy) event.preventDefault(); }}>
          <form className="handover-form" onSubmit={handleExecuteReturn}>
            <div>
              <h2 id="hub-return-title">Ghi nhận bàn giao tại Hub</h2>
              <p>Hoàn tất bước này sau khi đối chiếu và giao món đồ trực tiếp cho người nhận.</p>
            </div>
            <div className="handover-item">
              <h3>{returnItem.title}</h3>
              <p>#{returnItem.id.slice(0, 8)} · {returnItem.foundArea}</p>
            </div>
            <label>
              Ghi chú xác minh <span className="field-hint">(bắt buộc)</span>
              <textarea rows={3} required maxLength={2000}
                placeholder="Ví dụ: Người nhận nhận diện đúng móc khóa và vết xước."
                value={verificationNote} onChange={(event) => setVerificationNote(event.target.value)} disabled={handover.busy} />
            </label>
            <label className="checkbox-field">
              <input type="checkbox" required checked={confirmedHandover}
                onChange={(event) => setConfirmedHandover(event.target.checked)} disabled={handover.busy} />
              Tôi đã xác minh người nhận và giao món đồ trực tiếp tại Hub.
            </label>
            <ErrorNotice error={handover.error} />
            <div className="form-actions recovery-actions">
              <button type="button" className="button button-secondary" disabled={handover.busy}
                onClick={() => returnDialog.current?.close()}>Quay lại</button>
              <button type="submit" className="button" disabled={handover.busy || !confirmedHandover || !verificationNote.trim()}>
                {handover.busy ? "Đang ghi nhận…" : "Xác nhận đã trao trả"}
              </button>
            </div>
          </form>
        </dialog>
      )}

      {/* Modal Chi tiết Hiện vật lưu kho */}
      {inspectItem && (
        <div className="hub-modal-backdrop" onClick={() => setInspectItem(null)}>
          <div className="hub-modal-card" style={{ maxWidth: 680 }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <h3 style={{ margin: 0, fontSize: "1.25rem", fontWeight: 700, color: "#0f172a" }}>
                Chi tiết hiện vật lưu kho
              </h3>
              <button
                type="button"
                style={{ background: "none", border: "none", cursor: "pointer", color: "#64748b", fontSize: "1.25rem", padding: "0.25rem" }}
                onClick={() => setInspectItem(null)}
              >
                ✕
              </button>
            </div>

            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <Badge value={inspectItem.lifecycle} />
              <span style={{ fontSize: "0.8125rem", color: "#64748b", marginLeft: "auto" }}>
                Mã đồ: #{inspectItem.id.slice(0, 8)}
              </span>
            </div>

            <h2 style={{ fontSize: "1.25rem", fontWeight: 700, margin: 0, color: "#0f172a" }}>
              {inspectItem.title}
            </h2>

            <div>
              <h4 style={{ fontSize: "0.875rem", fontWeight: 600, color: "#475569", margin: "0 0 0.25rem" }}>
                Mô tả công khai
              </h4>
              <p style={{ background: "#f8fafc", padding: "0.75rem", borderRadius: 8, fontSize: "0.875rem", margin: 0, whiteSpace: "pre-wrap", border: "1px solid #e2e8f0" }}>
                {inspectItem.publicDescription || "Không có mô tả chi tiết."}
              </p>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem", fontSize: "0.875rem" }}>
              <div>
                <span style={{ color: "#64748b" }}>Khu vực nhặt:</span> <strong>{inspectItem.foundArea}</strong>
              </div>
              <div>
                <span style={{ color: "#64748b" }}>Ngày tạo bài:</span> <strong>{formatDate(inspectItem.createdAt, true)}</strong>
              </div>
            </div>

            {inspectItem.images && inspectItem.images.length > 0 && (
              <div>
                <h4 style={{ fontSize: "0.875rem", fontWeight: 600, color: "#475569", margin: "0 0 0.5rem" }}>
                  Hình ảnh hiện vật ({inspectItem.images.length})
                </h4>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: "0.75rem" }}>
                  {inspectItem.images.map((img) => (
                    <div key={img.id} style={{ borderRadius: 8, overflow: "hidden", border: "1px solid #e2e8f0", background: "#f1f5f9" }}>
                      <img src={img.url} alt="" style={{ width: "100%", height: 110, objectFit: "cover" }} />
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "0.5rem", borderTop: "1px solid #f1f5f9", paddingTop: "0.875rem" }}>
              <button type="button" className="button button-secondary" onClick={() => setInspectItem(null)}>
                Đóng
              </button>
              {inspectItem.lifecycle !== "returned" && (
                <button
                  type="button"
                  className="button"
                  onClick={() => {
                    const target = inspectItem;
                    setInspectItem(null);
                    handleOpenReturnModal(target);
                  }}
                >
                  <Icon name="check" size={16} />
                  <span>Tiến hành trao trả cho chủ</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
