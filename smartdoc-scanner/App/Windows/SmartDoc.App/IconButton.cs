using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Media;

namespace SmartDoc.App;

/// <summary>
/// Nút có icon vector và nhãn. Icon là `Geometry` trong Theme.xaml, không phụ thuộc font ký hiệu.
/// Tên truy cập (Narrator, UI Automation) luôn là nhãn; nút chỉ có icon lấy tên từ ToolTip, và đổi theo khi nhãn đổi.
/// </summary>
public class IconButton : Button
{
    public static readonly DependencyProperty IconProperty =
        DependencyProperty.Register(nameof(Icon), typeof(Geometry), typeof(IconButton), new PropertyMetadata(null));

    public static readonly DependencyProperty TextProperty =
        DependencyProperty.Register(nameof(Text), typeof(string), typeof(IconButton), new PropertyMetadata("", (d, _) => ((IconButton)d).UpdateName()));

    static IconButton()
    {
        ToolTipProperty.OverrideMetadata(typeof(IconButton), new FrameworkPropertyMetadata(null, (d, _) => ((IconButton)d).UpdateName()));
    }

    public Geometry? Icon
    {
        get => (Geometry?)GetValue(IconProperty);
        set => SetValue(IconProperty, value);
    }

    public string Text
    {
        get => (string)GetValue(TextProperty);
        set => SetValue(TextProperty, value);
    }

    public string AccessibleName => Text.Length > 0 ? Text : ToolTip as string ?? "";

    private void UpdateName() => AutomationProperties.SetName(this, AccessibleName);

    protected override AutomationPeer OnCreateAutomationPeer() => new IconButtonAutomationPeer(this);

    private sealed class IconButtonAutomationPeer(IconButton owner) : ButtonAutomationPeer(owner)
    {
        protected override string GetNameCore()
        {
            var name = base.GetNameCore();
            return string.IsNullOrEmpty(name) ? ((IconButton)Owner).AccessibleName : name;
        }
    }
}
