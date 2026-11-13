using SmartDoc.Core;
using Xunit;

namespace SmartDoc.Core.Tests;

public class PolicyTests
{
    [Fact]
    public void CodesAreFoundInOrderWithSeparatorsAndZeroReadAsLetter()
    {
        var codes = SerialPolicy.Codes("Số seri AB-12345678 rồi cd.654321 và EFO1234567");
        Assert.Equal(["AB 12345678", "CD 654321", "EF 01234567"], codes.Select(c => c.ToString()));
    }

    [Fact]
    public void CodesIgnoreNumbersGluedToOtherText()
    {
        Assert.Empty(SerialPolicy.Codes("MST 0312345678 và 123456789 và X 12345"));
    }

    [Fact]
    public void OneCandidateIsOnlyASuggestion()
    {
        var reading = SerialPolicy.Decide(["GIẤY CHỨNG NHẬN\nAB 12345678", "garbage", null]);
        Assert.Equal(SerialStatus.Suggested, reading.Status);
        Assert.Equal("AB 12345678", reading.Suggestion?.ToString());
        Assert.Equal(3, reading.VariantsRun);
        Assert.Equal(1, reading.VariantsFailed);
        Assert.NotEqual(SerialStatus.Auto, reading.Status);
    }

    [Fact]
    public void TiedCandidatesLeaveTheNameToTheUser()
    {
        var reading = SerialPolicy.Decide(["AB 12345678 CD 87654321", "AB 12345678 CD 87654321"]);
        Assert.Equal(SerialStatus.Missing, reading.Status);
        Assert.Null(reading.Suggestion);
        Assert.Equal(2, reading.Candidates.Count);
    }

    [Fact]
    public void LeadingCandidateWinsOverAStray()
    {
        var reading = SerialPolicy.Decide(["AB 12345678", "AB 12345678 CD 87654321"]);
        Assert.Equal("AB 12345678", reading.Suggestion?.ToString());
        Assert.Equal(2, reading.Candidates[0].Votes);
    }

    [Fact]
    public void ContentPageNeverSuggestsItsRegisterNumber()
    {
        var reading = SerialPolicy.Decide(["Thửa đất số 12, tờ bản đồ số 7. Diện tích 250 m². Số vào sổ: CS 00123456"]);
        Assert.True(reading.IsContentPage);
        Assert.True(reading.ContentMarkers >= 3);
        Assert.Equal(SerialStatus.Missing, reading.Status);
        Assert.Null(reading.Suggestion);
    }

    [Fact]
    public void OneMarkerIsNotAContentPage()
    {
        var reading = SerialPolicy.Decide(["GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT\nDiện tích\nAB 12345678"]);
        Assert.False(reading.IsContentPage);
        Assert.Equal(SerialStatus.Suggested, reading.Status);
    }

    [Fact]
    public void NothingReadIsMissing()
    {
        Assert.Equal(SerialStatus.Missing, SerialPolicy.Decide([null, null]).Status);
        Assert.Equal(SerialStatus.Missing, SerialPolicy.Decide([]).Status);
    }
}

public class DeskPlanTests
{
    private static readonly Guid Lot = Guid.NewGuid();

    [Fact]
    public void NewCaseStartsWithGcnThenContinuesInTheSameCase()
    {
        var plan = new DeskPlan(Lot);
        Assert.Equal(new ScanTarget.NewCase(Lot), plan.Target);
        var record = Guid.NewGuid();
        plan.DidSave(record);
        Assert.Equal(new ScanTarget.Gcn(Lot, record), plan.Target);
        plan.Show(DocumentKind.GT);
        Assert.Equal(new ScanTarget.Gt(Lot, record), plan.Target);
        plan.NextCase();
        Assert.Equal(new ScanTarget.NewCase(Lot), plan.Target);
    }

    [Fact]
    public void SwitchingBeforeTheFirstPageChangesTheOpeningKindForLaterCases()
    {
        var plan = new DeskPlan(Lot);
        plan.Show(DocumentKind.GT);
        Assert.Equal(new ScanTarget.NewCaseFromGT(Lot), plan.Target);
        plan.DidSave(Guid.NewGuid());
        plan.NextCase();
        Assert.Equal(DocumentKind.GT, plan.Kind);
        Assert.Equal(new ScanTarget.NewCaseFromGT(Lot), plan.Target);
    }

    [Fact]
    public void ContinuingAnExistingCaseKeepsGcnAsTheOpeningKind()
    {
        var record = Guid.NewGuid();
        var plan = new DeskPlan(Lot, record, DocumentKind.GT);
        Assert.Equal(new ScanTarget.Gt(Lot, record), plan.Target);
        plan.Show(DocumentKind.GCN);
        Assert.Equal(DocumentKind.GCN, plan.FirstKind);
        plan.NextCase();
        Assert.Equal(new ScanTarget.NewCase(Lot), plan.Target);
    }
}

public class LotsTests
{
    private static Batch Named(string name) => new() { Id = Guid.NewGuid(), Name = name };
    private static readonly DateOnly Day = new(2026, 11, 4);

    [Fact]
    public void ExactNameWinsThenPlainLegacyThenAnySameDay()
    {
        var exact = Named("04.11.26");
        var legacy = Named("4.11.26");
        var session = Named("4.11.26pm");
        Assert.Same(exact, Lots.DefaultBatch([session, legacy, exact], Day));
        Assert.Same(legacy, Lots.DefaultBatch([session, legacy], Day));
        Assert.Same(session, Lots.DefaultBatch([session], Day));
        Assert.Null(Lots.DefaultBatch([Named("03.11.26")], Day));
    }

    [Fact]
    public void NewLotNumbersFollowTheDayIncludingLegacyNames()
    {
        Assert.Equal("04.11.26", Lots.NewBatchName([], Day));
        Assert.Equal("04.11.26-2", Lots.NewBatchName(["04.11.26"], Day));
        Assert.Equal("04.11.26-3", Lots.NewBatchName(["4.11.26", "4.11.26-2"], Day));
        Assert.Equal("04.11.26-2", Lots.NewBatchName(["03.11.26", "4.11.26am"], Day));
    }
}
